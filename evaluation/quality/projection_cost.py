"""Cost of repeated Java projections, in alternating fresh processes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

from .replay import _check, _json


def worker(reverse):
    from evaluation.cwe.replay import engine_digest
    from . import allocation_oracle as allocation, numeric, restriction_oracle as r, scope_oracle as scope

    engine = engine_digest()
    costs = {}
    cases, symbols = [], []
    for _,(queries,_),(objects,_) in numeric.groups(numeric.registration()):
        cases.extend(objects)
        symbols.extend(queries)
    raw, cost = allocation.run(cases,"allocation_contexts",reverse=reverse)
    rows = raw["rows"]
    _check(raw["engine"]==engine and all(x["first"]==x["repeat"] for x in rows),
           "allocation response changed")
    costs["allocation"] = dict(first=cost["firstNs"],repeat=cost["repeatNs"],
                               snapshots=cost["snapshots"],n=len(rows),digest=allocation._digest(rows))

    timing = {}
    replies = scope.predict(symbols,"scoped_symbols",reverse=reverse,times=timing)
    _check(all(x["same"] for x in replies["rows"]),"declaration response changed")
    costs["scope"] = dict(first=timing["firstNs"],repeat=timing["repeatNs"],n=len(symbols),
                          digest=scope.digest(replies))
    for cohort in r.LOCKS:
        questions,_ = r.freeze(cohort)
        packet = r._measure(questions,engine,reverse)
        costs[cohort] = dict(first=packet["coldNs"],repeat=packet["repeatNs"],
                             n=len(questions),digest=packet["digest"])
    return dict(engine=engine,results=costs)


def summarize(pairs):
    _check(len(pairs)>=4 and len(pairs)%4==0,"expected complete rounds")
    out = {}
    for side in ("base","head"):
        hashes = {p[side]["engine"] for p in pairs}
        _check(len(hashes)==1,"changed engine")
        for i,row in enumerate(pairs):
            _check(list(row["order"])==(["base","head"] if i%2==0 else ["head","base"])
                   and row["reverse"]==bool((i//2)%2),"unbalanced processes")
    for group in ("allocation","scope","dev","sealed"):
        samples = {key:[p[key]["results"][group] for p in pairs] for key in ("base","head")}
        records = samples["base"]+samples["head"]
        _check(len({(x["n"],x.get("snapshots")) for x in records})==1,"sample mismatch")
        hashes = {k:{x["digest"] for x in rows} for k,rows in samples.items()}
        _check(len(hashes["base"])==len(hashes["head"])==1 and
               (group in {"dev","sealed"} or hashes["base"]==hashes["head"]),"unstable observations")
        result = out[group] = dict(n=records[0]["n"])
        for phase in ("first","repeat"):
            a,b = ([r[phase] for r in rows] for rows in samples.values())
            _check(min(a+b)>0,"nonpositive duration")
            result[phase] = dict(baseMs=round(median(a)/1e6,3),headMs=round(median(b)/1e6,3),
                                 pairedPercent=round(median((y/x-1)*100 for x,y in zip(a,b,strict=True)),2))
    return out


def run(base,head,rounds):
    _check(rounds>=4 and rounds%4==0,"choose complete rounds")
    paths = dict(base=base.resolve(),head=head.resolve())
    pairs = []
    for i in range(rounds):
        pair = dict(order=list(paths)[::(-1 if i%2 else 1)],reverse=bool((i//2)%2))
        for key in pair["order"]:
            arg = [sys.executable,"-E","-B","-c",
                   "import sys;sys.path.insert(0,sys.argv[1]);import jstring;sys.path.pop(0);"
                   "from evaluation.quality.projection_cost import worker;"
                   "import json;print(json.dumps(worker(bool(int(sys.argv[2])))))",
                   str(paths[key]),str(int(pair["reverse"]))]
            pair[key] = json.loads(subprocess.check_output(arg,timeout=90))
        pairs.append(pair)
    return dict(pairs=pairs,stats=summarize(pairs))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base",type=Path)
    cli.add_argument("head",type=Path)
    cli.add_argument("--rounds",type=int,default=12)
    print(_json(run(**vars(cli.parse_args()))).decode().strip())
