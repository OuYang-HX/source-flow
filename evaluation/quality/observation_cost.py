"""Measure public supplementary queries, isolated from the ordinary PR workload.

Keep all original positions. Options that specifically lower a typed limit
or test invalid internal limits do not have a corresponding public call.
"""
from __future__ import annotations

import argparse
from collections import Counter
import gc
import math
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import tracemalloc

from evaluation.cwe.replay import engine_digest
from jstring import Inspector
from . import guard_effects, object_relations, query_outline
from .replay import _check, _json
from .structural import _sha


def _sets():
    for before,after,rows in [
            ("syntax","query_outline",query_outline.freeze()[0]),
            ("object_paths","object_relations",object_relations.cases()),
            ("inferred_constraints","guard_effects",guard_effects.cases())]:
        items = []
        for q in rows:
            if q.get("options"):
                continue
            span = q["selection"]
            if isinstance(span,dict):
                span = span["byteOffset"]
                span = span["start"],span["end"]
            items.append((q.get("id",q.get("key")),q["file"],q.get("text",q.get("source")),*span))
        yield before,after,items,len(rows)-len(items)


def _clock(items,key):
    answers,states = {},Counter()
    times = {"first":[],"repeat":[]}
    for label,file,source,start,end in items:
        t = perf_counter_ns()
        view = Inspector({file:source})
        first = view.at(file,start,end,facts=key)["facts"][key]
        times["first"].append(perf_counter_ns()-t)
        t = perf_counter_ns()
        again = view.at(file,start,end,facts=key)["facts"][key]
        times["repeat"].append(perf_counter_ns()-t)
        _check(first==again and label not in answers,"different repeats or duplicate labels")
        answers[label] = first
        states["complete" if first["complete"] else "unknown"] += 1
        del view
    return dict(identity=_sha(_json(answers)),states=states,**times)


def _memory(items,key):
    # Exclude the compiler, benchmark input construction and lazy module
    # import from the clock. Do not charge Python allocation tracing as latency.
    gc.collect()
    tracemalloc.start()
    try:
        holders = []
        for _,file,source,start,end in items:
            view = Inspector({file:source})
            view.at(file,start,end,facts=key)
            holders.append(view)
        gc.collect()
        live,peak = tracemalloc.get_traced_memory()
        return dict(views=len(holders),liveBytes=live,peakBytes=peak)
    finally:
        tracemalloc.stop()


def summarize(packets):
    summary = {}
    for key,packet in packets.items():
        group,n = packet["trials"],packet["n"]
        _check(len(group)>=4 and len(group)%4==0 and
               len({r["identity"] for r in group})==1 and
               all(r["states"]==group[0]["states"] and sum(r["states"].values())==n for r in group),
               "unstable cost panel")
        memory = packet["memory"]
        _check(memory["views"]==n and 0<memory["liveBytes"]<=memory["peakBytes"],"bad trace")
        series = summary[key] = dict(n=n,excluded=packet["excluded"],observed=group[0]["states"],
                                     identity=group[0]["identity"],memory=memory)
        for phase in ("first","repeat"):
            values = [sorted(r[phase]) for r in group]
            _check(all(len(nums)==n and 0<nums[0] for nums in values),"bad time values")
            series[phase] = dict(medianUs=round(median(median(nums) for nums in values)/1000,3),
                                 p95Us=round(median(nums[math.ceil(.95*n)-1] for nums in values)/1000,3))
    return summary


def run(rounds):
    _check(rounds>=4 and rounds%4==0,"use complete balanced groups")
    engine,packets = engine_digest(),{}
    for before,after,items,excluded in _sets():
        for key in (before,after):
            _clock(items[:1],key)
            packets[key] = dict(n=len(items),excluded=excluded,trials=[])
        for i in range(rounds):
            for key in ((after,before) if i%2 else (before,after)):
                packets[key]["trials"].append(_clock(items[::-1] if i%4>=2 else items,key))
        for key in (before,after):
            packets[key]["memory"] = _memory(items,key)
    _check(engine_digest()==engine,"changed benchmark engine")
    return dict(engine=engine,panels=packets,stats=summarize(packets))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rounds",type=int,default=12)
    cli.add_argument("--out",required=True,type=Path)
    opts = cli.parse_args()
    data = run(opts.rounds)
    with opts.out.open("xb") as stream:
        stream.write(_json(data))
    print(_json(data["stats"]).decode().strip())
