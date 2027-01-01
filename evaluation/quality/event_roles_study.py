"""Replay every original marker hit, with and without corroborated action routing."""
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import atlas, branch_probe, event_requirement_study as base, marker_roles_study as roles
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"event_roles"
OLD, NEW = base.QUEUE,"event-observations"


def register():
    return dict(script=digest(Path(__file__)), base=digest(base.ROOT/"checks.json"),
                reader=digest(Path(roles.__file__)))


def inputs():
    checks = read(base.ROOT/"checks.json")
    _check(checks["registration"]==base.register(),"changed original tasks")
    data = branch_probe.load(base.ROOT/"replies.json.gz",checks["raw"])
    rows = base.tasks()
    for file,(k,src,_) in base.calls.population(rows).items():
        c = rows[k]
        raw = src.encode()
        marks = [dict(file=c["file"],ruleId=rule,text=raw[a:b].decode(),
                      range=dict(byteOffset=dict(start=a,end=b))) for rule,a,b in data["hits"][file]]
        yield k,c,raw,marks,data["answers"][k]["report"]["items"][0]["after"]


def run(c, data, marks, q, times):
    opts = dict(c["options"])
    if q==NEW:
        opts.update(classify="markers")
    t = perf_counter_ns()
    report = review(None,{c["file"]:data},marks,facts=c["fact"],contract=opts,whole_match=True)
    u = perf_counter_ns()
    page = context_json(report,queue=q)
    times[q+"Page"] += perf_counter_ns()-u
    times[q] += u-t
    return dict(report=report,size=len(page),queue=json.loads(page)["queue"])


def score(packet):
    total,seen = Counter(),set()
    for k,c,raw,marks,original in inputs():
        seen.add(k)
        old,new = packet[k][OLD],packet[k][NEW]
        a,first = roles._wire(old,OLD,marks)
        b,last = roles._wire(new,NEW,marks)
        target = c["start"],c["end"]
        _check(a[target]==b[target]==original and
               (target in first)==(target in last)==(c["expected"]!="absent"),"different target")
        anchor = original["facts"][c["fact"]]
        steps = {roles._span(row["site"]):row for row in anchor["events"]}
        names = sorted(c["options"]["events"])
        _check(last<=first and first-{target}==set(a)-{target},"different initial routing")
        total.update(inputs=1,raw=len(a),selected=len(last),prior=len(first),oldBytes=old["size"],
                     newBytes=new["size"],supporting=len(first-last))
        total[c["expected"]] += 1
        for site in first-last:
            f = b[site]["facts"][c["fact"]]
            step = steps.get(site)
            _check(site!=target and anchor["complete"] and step and f["comparison"]=="support"
                   and f["action"]==step["action"] and f["policy"]==anchor["policy"]
                   and raw[site[0]:site[1]].split(b"(",1)[0]==names[f["action"]].encode(),
                   "uncorroborated action")
        _check(len(first-last)==new["queue"]["supporting"],"incomplete count")
    _check(seen==packet.keys() and total["raw"]==4150 and total["prior"]==3790,"different scope")
    return total


def capture(folder):
    packet,times = {},Counter()
    for i,(key,c,data,marks,_) in enumerate(inputs()):
        packet[key] = {q:run(c,data,marks,q,times) for q in ((OLD,NEW) if i%2 else (NEW,OLD))}
    counts = score(packet)
    folder.mkdir(parents=True,exist_ok=False)
    atlas._save(folder/"checks.json",dict(engine=engine_digest(),registration=register(),timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz",packet),counts=counts))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(register()==checks["registration"],"different selection")
    total = score(branch_probe.load(folder/"replies.json.gz",checks["raw"]))
    _check(total==checks["counts"],"changed totals")
    return total


if __name__=="__main__":
    print(observations())
