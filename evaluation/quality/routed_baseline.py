"""Measure the old unconditional dependency queue with the same masks and sites."""
from collections import Counter
import json
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_queue import select
from . import routed_text_study as panel
from .replay import _check, _json


def collect():
    start = perf_counter_ns()
    cases = panel.tasks()
    answers = {}
    elapsed = 0
    for key,c in cases.items():
        a,b = c["start"],c["end"]
        src = c["source"].encode()
        file = c["file"]
        record = dict(file=file,ruleId="call-"+file.rsplit(".",1)[-1],
                      text=src[a:b].decode(),range=dict(byteOffset=dict(start=a,end=b)))
        options = {k:v for k,v in c["options"].items() if k!="where"}
        t = perf_counter_ns()
        report = review(None,{file:src},[record],whole_match=True,facts="argument_dependency",contract=options)
        kept = bool(select(report,"argument-dependency")[0])
        elapsed += perf_counter_ns()-t
        item, = report["items"]
        side = item["after"]
        _check(side["byteOffset"]==record["range"]["byteOffset"],"changed selection")
        answers[key] = [side["facts"]["argument_dependency"]["comparison"],kept]
    return dict(engine=engine_digest(),registration=panel.register(),answers=answers,
                timeNs=elapsed,totalNs=perf_counter_ns()-start)


def summary(packet):
    _check(packet["registration"]==panel.register(),"changed panel")
    tasks = panel.tasks()
    _check(packet["answers"].keys()==tasks.keys(),"missing answer")
    totals = Counter()
    for k,(answer,kept) in packet["answers"].items():
        _check(answer in ("unknown","present","absent") and type(kept) is bool,"invalid answer")
        expected = tasks[k]["expected"]
        if expected=="unknown":
            totals["guards"] += 1
            totals["guardDeferred"] += int(not kept)
            totals["guardUnknown"] += int(answer=="unknown")
        else:
            totals["unknown"] += int(answer=="unknown")
            totals[("tp" if expected=="present" else "fp") if kept else
                   ("fn" if expected=="present" else "tn")] += 1
    return totals


if __name__=="__main__":
    import sys
    from pathlib import Path
    if len(sys.argv)==1:
        print(summary(json.loads((panel.ROOT/"baseline.json").read_bytes())))
    else:
        result = collect()
        with Path(sys.argv[1]).open("xb") as out:
            out.write(_json(result))
        print(summary(result))
