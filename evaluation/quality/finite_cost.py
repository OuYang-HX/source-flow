"""Clock the opt-in contracts separately from the existing PR workload."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import alias_events, drawing_schedules, input_exercises
from .replay import _check, _json
from .structural import _sha


def inventory():
    groups = {name:[] for name in ("predicate_table","sql_predicate","byte_order","alias_events","interleavings")}
    for q in input_exercises.freeze()[0]:
        groups[q["fact"]].append(({q["file"]:q["source"]},q["file"],q["site"]["byteOffset"],q["contract"]))
    for row in alias_events.freeze()[0]:
        span = {k:row[k] for k in ("start","end")}
        groups["alias_events"].append(({row["file"]:row["source"]},row["file"],span,row["contract"]))
    for row in drawing_schedules.register()["queries"]:
        selection = row["target"]
        span = {k:selection[k] for k in ("start","end")}
        groups["interleavings"].append((row["files"],selection["file"],span,row["contract"]))
    return groups


def _time(items,name,reverse):
    from jstring import Inspector

    outcomes,first,warm,grades = [],[],[],Counter()
    for files,file,site,contract in items[::-1 if reverse else 1]:
        def query():
            try:
                return view.assess(file,**site,fact=name,contract=contract)["facts"][name]
            except ValueError:
                return dict(rejected=True)

        start = perf_counter_ns()
        view = Inspector(files)
        result = query()
        first.append(perf_counter_ns()-start)
        start = perf_counter_ns()
        again = query()
        warm.append(perf_counter_ns()-start)
        _check(again==result,"different repeat "+name)
        grades["rejected" if result.get("rejected") else "complete" if result.get("complete") else "unknown"] += 1
        outcomes.append(_sha(_json(result)))
    if reverse:
        outcomes.reverse()

    def stats(values):
        return dict(total=sum(values),median=median(values),p95=sorted(values)[math.ceil(len(values)*.95)-1],
                    maximum=max(values))
    return dict(n=len(items),answers=_sha(_json(outcomes)),counts=grades,first=stats(first),repeat=stats(warm))


def summarize(samples):
    _check(len(samples)>=4 and not len(samples)%2,"incomplete paired timings")
    result = {}
    for key,n in (("predicate_table",200),("sql_predicate",20),("byte_order",40),
                  ("alias_events",650),("interleavings",1402)):
        rows = [s[key] for s in samples]
        _check(all(r["n"]==n and r["counts"]==rows[0]["counts"] and
                   r["answers"]==rows[0]["answers"] and sum(r["counts"].values())==n for r in rows),
               "inconsistent timing series "+key)
        stats = result[key] = {k:rows[0][k] for k in ("n","counts","answers")}
        for k in ("first","repeat"):
            for r in rows:
                t = r[k]
                _check(0 < t["median"] <= t["p95"] <= t["maximum"] <= t["total"],"invalid clock data")
            stats[k] = {name+"Us":round(median(r[k][name] for r in rows)/1000,3)
                        for name in ("total","median","p95","maximum")}
    return result


def run(rounds):
    groups = list(inventory().items())
    engine = engine_digest()
    # Each pass uses fresh views. Discard only a full, unscored module warm-up.
    for name,items in groups:
        _time(items[:1],name,False)
    samples = []
    for i in range(rounds):
        reverse = bool(i%2)
        samples.append({name:_time(items,name,reverse) for name,items in groups[::-1 if reverse else 1]})
    _check(engine_digest()==engine,"changed timing engine")
    return dict(engine=engine,samples=samples,stats=summarize(samples))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds",type=int,default=12)
    args = parser.parse_args()
    print(_json(run(args.rounds)).decode().strip())
