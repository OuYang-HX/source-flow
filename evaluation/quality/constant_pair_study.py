"""Paired argument comparison using only already located drawing inputs."""
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import argument_selector, atlas, branch_probe, constant_pair_cases as cards
from . import measure_study, question_panel as panel, text_origin_study
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "constant_pairs"
OPTIONS = dict(boundary="snapshot", selection="argument", returns="text",
               resolution="direct-names", callerIndex="by-name")
QUEUE = "text-change"


def tasks():
    pairs, sites = {}, {}
    for c in cards.cases():
        k, target = c["id"], c["target"].encode()
        call = b"draw(" + target + b")"
        _check(k not in pairs, "duplicate card")
        pairs[k] = dict(c, language=text_origin_study.LANGS[c["file"].rsplit(".",1)[1]])
        for side in ("before","after"):
            raw = c[side].encode()
            _check(raw.count(call)==1, "expected an unambiguous argument")
            a = raw.index(call)
            sites[k+side] = dict(file=c["file"], language=pairs[k]["language"], source=c[side],
                                 start=a, end=a+len(call), argStart=a+5, argEnd=a+len(call)-1)
    _check(len(pairs)==84, "different count")
    return pairs, sites


def register():
    pairs, sites = tasks()
    r = panel.register(__file__,cards,sites,OPTIONS)
    r["pairs"] = atlas._hash(pairs)
    r["scripts"]["argument_selector.py"] = digest(Path(argument_selector.__file__))
    return r


def _record(c):
    raw = c["source"].encode()
    def part(a,b):
        return dict(text=raw[a:b].decode(),range=dict(byteOffset=dict(start=a,end=b)))
    a,b,lo,hi = panel.position(c)
    return dict(file=c["file"],ruleId=panel.calls.label(c),**part(a,b),
                metaVariables=dict(single={"X":part(lo,hi)}))


def capture(folder):
    pairs, sites = tasks()
    selector = panel.selector(sites)
    start = perf_counter_ns()
    hits = argument_selector.locate(sites,selector)
    times = Counter(locate=perf_counter_ns()-start)
    _, reached = panel.account(sites,hits)
    answers = {}
    for i,(k,c) in enumerate(pairs.items()):
        if not {k+"before",k+"after"} <= reached:
            continue
        file = c["file"]
        left, right = {file:c["before"].encode()}, {file:c["after"].encode()}
        old, new = [_record(sites[k+s]) for s in ("before","after")]
        result = answers[k] = {}
        for align in (False,True) if i%2 else (True,False):
            label = "aligned" if align else "baseline"
            start = perf_counter_ns()
            report = review(left,right,[new],before_records=[old],captures="X",facts="argument_sources",
                            contract=OPTIONS,align_text_origins=align)
            mid = perf_counter_ns()
            page = context_json(report, queue=QUEUE if align else None)
            times[label] += mid-start
            times[label+"Page"] += perf_counter_ns()-mid
            result[label] = dict(report=report, size=len(page), sent=bool(json.loads(page)["items"]))
    packet = dict(hits=hits,answers=answers)
    result = score(packet)
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"calls.yml").write_bytes(selector)
    atlas._save(folder/"checks.json",dict(registration=register(),engine=engine_digest(),timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz",packet),scores=atlas._hash(result)))


def score(packet):
    pairs, sites = tasks()
    scan, reached = panel.account(sites,packet["hits"])
    _check(packet["answers"].keys()=={k for k in pairs if {k+"before",k+"after"} <= reached},
           "missing or extra pair")

    def grade(k,c):
        regular = c["expected"] is not None
        counts = Counter(regular=int(regular),guards=int(not regular),missing=int(k not in packet["answers"]))
        kept = old = False
        if k in packet["answers"]:
            a, b = (packet["answers"][k][s] for s in ("baseline","aligned"))
            plain = a["report"]
            new = b["report"]
            _check(new.get("textAlignment")=="origins" and len(new["items"])==1, "unpaired position")
            item, = new["items"]
            _check({name:v for name,v in new.items() if name not in ("textAlignment","items")}
                   == {name:v for name,v in plain.items() if name!="items"}
                   and [{name:v for name,v in item.items() if name!="textDelta"}]==plain["items"],
                   "underlying decisions changed")
            for side in ("before","after"):
                pos = sites[k+side]
                _check(item[side]["byteOffset"]==dict(start=pos["argStart"],end=pos["argEnd"]),
                       "different capture")
            for data, question in ((a,None),(b,QUEUE)):
                page = context_json(data["report"],queue=question)
                _check(len(page)==data["size"] and not json.loads(page)["omitted"]
                       and bool(json.loads(page)["items"]) is data["sent"], "changed page")
            old, kept = a["sent"], b["sent"]
            counts.update(oldBytes=old*a["size"],bytes=kept*b["size"])
            delta = item["textDelta"]
            if regular:
                if delta["complete"] is not True:
                    counts["unknown"] += 1
                else:
                    counts["exact" if delta["comparison"]==c["expected"] else "wrong"] += 1
            else:
                counts["guardFailures"] += int(not kept or delta["complete"] or delta["comparison"]!="unknown")
        if regular:
            wanted = c["expected"]=="changed"
            counts[measure_study._matrix(wanted,kept)] += 1
            counts["old_"+measure_study._matrix(wanted,old)] += 1
        counts.update(selected=int(kept),oldSelected=int(old),lost=int(old and not kept and c["expected"]!="equal"))
        return counts

    return dict(scan=scan, **measure_study._summarize(pairs,grade))


def observations(folder=ROOT):
    meta = read(folder/"checks.json")
    _check(meta["registration"]==register() and (folder/"calls.yml").read_bytes()==panel.selector(tasks()[1]),
           "different inputs or selectors")
    result = score(branch_probe.load(folder/"replies.json.gz",meta["raw"]))
    _check(meta["scores"]==atlas._hash(result),"different grades")
    return result


if __name__=="__main__":
    print(observations()["total"])
