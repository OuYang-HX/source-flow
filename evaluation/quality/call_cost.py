"""Paired sampling in fresh Python processes for the two Java evidence contracts."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys

from .replay import _check, _json


def worker(reverse):
    from evaluation.cwe.replay import engine_digest
    from . import invocation_applicability as app, return_evidence as ret
    from jstring import Inspector

    # Both arms use one unscored snapshot to load the same parser and fact modules.
    code = "class Color { static int tint(){return 2;} }"
    i = code.index("2")
    Inspector({"Color.java":code}).at("Color.java",i,i+1,facts=app.FACT)
    current = engine_digest()
    totals = {}
    for key in (("returns","applicable") if not reverse else ("applicable","returns")):
        a = key=="applicable"
        raw = app.run(current,reverse) if a else ret.evaluate(ret.manifest(),current,reverse)
        _check(not raw["changes" if a else "mutations"], "unstable observation")
        stats = {}
        for moment,col in (("first","initial" if a else "firstNs"),("repeat","repeat" if a else "repeatNs")):
            data = sorted(r[col] for r in raw["ns"].values())
            stats[moment] = dict(total=sum(data),p95=data[math.ceil(.95*len(data))-1])
        totals[key] = dict(n=len(data),responses=raw["answerDigest"],**stats)
    return dict(engine=current,results=totals)


def summarize(pairs):
    _check(len(pairs)>=4 and len(pairs)%4==0,"incomplete pairs")
    for i,p in enumerate(pairs):
        _check(p["order"]==(["base","head"] if not i%2 else ["head","base"]) and
               p["reverse"] is bool(i//2%2),"unbalanced order")
    result = {}
    for key,n in (("applicable",82),("returns",110)):
        groups = []
        for arm in ("base","head"):
            entries = [p[arm]["results"][key] for p in pairs]
            _check(len({p[arm]["engine"] for p in pairs})==1 and len({x["responses"] for x in entries})==1
                   and {x["n"] for x in entries}=={n},"different samples")
            groups.append(entries)
        stats = result[key] = {}
        for phase in ("first","repeat"):
            for field in ("total","p95"):
                left,right = ([row[phase][field] for row in group] for group in groups)
                _check(min(left+right)>0,"nonpositive sample")
                stats[phase+"-"+field] = dict(baseMs=round(median(left)/1e6,4),headMs=round(median(right)/1e6,4),
                    pairedPercent=round(median((b/a-1)*100 for a,b in zip(left,right,strict=True)),2))
    return result


def run(base,head,rounds):
    _check(rounds>=4 and rounds%4==0,"choose complete rounds")
    paths = dict(base=base.resolve(),head=head.resolve())
    data = []
    for i in range(rounds):
        pair = dict(order=list(paths)[::(-1 if i%2 else 1)],reverse=bool(i//2%2))
        for arm in pair["order"]:
            # Use the selected package and the same observer for both revisions.
            cmd = [sys.executable,"-E","-B","-c",
                   "import sys,json;sys.path.insert(0,sys.argv[1]);import jstring;sys.path.pop(0);"
                   "from evaluation.quality.call_cost import worker;"
                   "print(json.dumps(worker(bool(int(sys.argv[2])))))",
                   str(paths[arm]),str(int(pair["reverse"]))]
            pair[arm] = json.loads(subprocess.check_output(cmd,timeout=90))
        data.append(pair)
    return dict(pairs=data,stats=summarize(data))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base",type=Path)
    cli.add_argument("head",type=Path)
    cli.add_argument("--rounds",type=int,default=24)
    print(_json(run(**vars(cli.parse_args()))).decode().strip())
