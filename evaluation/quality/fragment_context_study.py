"""Separate context recovery from authoritative decisions and work queues."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from . import (atlas, finite_positions as positions, paper_region_public as paper,
               sketch_anchor_study as drawings, virtual_classes_public as classes)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"fragment_context"


def tasks():
    rows = {}
    for split,second in (("calibration",False),("heldout",True)):
        for language,ext in drawings.EXT.items():
            good,spans = drawings.render(language,[("caption","a","A")],second)
            rule,a,b = spans[0]
            token = good.encode()[a:b]
            spot = good.index(token.decode())
            for variant,source in (("clean",good),("later",good+(") @\n" if second else "@ )\n")),
                                   ("inside",good[:spot]+"@ ) "+good[spot:])):
                if second:
                    source = source.replace("\n","\r\n")
                name = f"Page{len(rows)}.{ext}"
                start = source.encode().index(token)
                rows[name] = (split+"-"+language+"-"+variant,source,[[rule,start,start+len(token)]])
    _check(len(rows)==66,"drawing count")
    return rows


def _pair(name,source,hits,**options):
    raw = source.encode()
    records = [dict(file=name,ruleId=rule,text=raw[a:b].decode(),range=dict(byteOffset=dict(start=a,end=b)))
               for rule,a,b in hits]
    times = []
    for active in (False,True):
        start = perf_counter_ns()
        current = review(None,{name:raw},records,whole_match=True,fragment_context=active,**options)
        times.append(perf_counter_ns()-start)
        if not active:
            baseline = current
    check = deepcopy(current)
    check.pop("fragmentContext",None)
    for item in check["items"]:
        item["after"].pop("fragment",None)
    _check(check==baseline,"fragment changed primary report")
    if not current["sourceErrors"]:
        _check(current==baseline,"fragment changed a valid file")
    return current,times


def run(rows,hits):
    result = {}
    for name,(key,source,expected) in rows.items():
        rule,a,b = expected[0]
        if expected[0] not in hits[name]:
            result[key] = dict(missing=True)
            continue
        report,times = _pair(name,source,expected,facts="syntax")
        item, = report["items"]
        frag = item["after"].get("fragment")
        _check(item["needsReview"] and report["summary"]["needsReview"]==1,"lost review")
        if frag:
            _check(frag["contextOnly"] is True and frag["line"]==1+source.encode()[:a].count(b"\n")
                   and frag["scope"]["start"]<=a<b<=frag["scope"]["end"]<=len(source.encode()),
                   "bad fragment context")
        result[key] = dict(damaged=bool(report["sourceErrors"]),hint=bool(frag),
                           timesNs=times,raw=atlas._hash(report),bytes=len(context_json(report)))
    return result


def _external(name,source,rules,labels,fact,contract):
    hits = positions.collect({name:(name,source,[])},rules)[name]
    report,times = _pair(name,source,hits,facts=fact,contract=contract)
    queue = fact.replace("_","-")
    selected,counts = select(report,queue)
    _check(len(selected)==len(hits)==counts["pending"] and report["sourceErrors"],"lost invalid hit")
    results = {}
    for item in report["items"]:
        side = item["after"]
        line = 1+source.encode()[:side["byteOffset"]["start"]].count(b"\n")
        if line not in labels:
            continue
        frag = side.get("fragment",{})
        signal = frag.get("observation",{})
        _check(line not in results and (not frag or frag["contextOnly"] and frag["line"]==line),
               "incorrect site")
        result = "unknown"
        if signal:
            positive,diagnostic = labels[line]
            emitted = signal["comparison"]=="present"
            if diagnostic:
                emitted = signal["diagnostic"]==diagnostic
            result = "same" if positive==emitted else "different"
        results[line] = [bool(frag),result]
    for line in labels:
        results.setdefault(line,[False,"missing"])
    return dict(timesNs=times,hits=len(hits),kept=len(selected),rows=results,trace=atlas._hash(report))


def public(class_root,paper_root):
    labels,_,views = classes.load(class_root)
    texts,annotations,_,_ = paper.inventory(paper_root)
    return dict(classes=_external("Classes.cpp",views["Whole.cpp"][0],classes.RULES,labels,"class_hierarchy",
                                  dict(model="destructorAccess")),
                returns=_external("Returns.cpp",texts["Whole.cpp"],paper.RULES,
                                  {row["line"]:(row["group"]!="silent",None) for row in annotations.values()},
                                  "return_region",paper.CONTRACT))


def register(rows):
    return dict(population=positions.inventory(rows,drawings.RULES),files={
        p.name:digest(p) for p in map(Path,(__file__,drawings.__file__,positions.__file__,classes.__file__,paper.__file__))})


def capture(folder,class_root,paper_root):
    rows = tasks()
    hits = positions.collect(rows,drawings.RULES)
    data = dict(engine=engine_digest(),registration=register(rows),hits=hits,readings=run(rows,hits),
                external=public(class_root,paper_root))
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"checks.json").write_bytes(_json(data))
    print(summarize(data))


def summarize(data):
    rows = tasks()
    _check(register(rows)==data["registration"],"changed experiment")
    _,reached = positions.account(rows,drawings.RULES,data["hits"])
    result = {}
    for _,(key,_,_) in rows.items():
        split,lang,role = key.split("-")
        reading = data["readings"][key]
        c = result.setdefault(split+"-"+role,Counter())
        c["total"] += 1
        if key not in reached:
            _check(reading=={"missing":True},"missing locator not counted")
            c["missing"] += 1
            continue
        c["damaged"] += int(reading["damaged"])
        c["hint"] += int(reading["hint"])
        c["before"] += reading["timesNs"][0]
        c["after"] += reading["timesNs"][1]
    for name,item in data["external"].items():
        _check(item["hits"]==item["kept"] and len(item["rows"])==28,"public denominator")
        result[name] = Counter(v for _,v in item["rows"].values())
    return result


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",nargs=3,type=Path)
    args=p.parse_args()
    if args.capture:
        capture(*args.capture)
    else:
        print(summarize(read(ROOT/"checks.json")))
