"""Pair identical object relation queries on two trusted versions in fresh interpreters."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys

from .observation_cost import summarize as aggregate
from .replay import _check, _json


_COLLECT = """
from evaluation.quality import observation_cost as cost
from evaluation.cwe.replay import engine_digest
import json,sys
key = 'object_relations'
items,excluded = next((rows,n) for _,k,rows,n in cost._sets() if k==key)
cost._clock(items[:1],key)
packet=cost._clock(items[::-1] if sys.argv[1]=='reverse' else items,key)
if sys.argv[2]=='memory':
    packet['memory']=cost._memory(items,key)
print(json.dumps(dict(engine=engine_digest(),excluded=excluded,size=len(items),packet=packet)))
"""


def summarize(samples):
    _check(samples and len(samples)%4==0,"expected balanced rounds")
    pairs = {}
    for tag in ("base","head"):
        engine = samples[0][tag]["engine"]
        memory = samples[0][tag]["packet"]["memory"]
        rounds = []
        for i,row in enumerate(samples):
            record = row[tag]
            _check(record["size"]==58 and record["excluded"]==2 and record["engine"]==engine and
                   row["reverse"]==bool(i&2) and row["headFirst"]==bool(i&1),"different protocol")
            record = record["packet"]
            _check(("memory" in record)==(i==0),"unexpected memory trial")
            rounds.append({k:v for k,v in record.items() if k!="memory"})
        panel = dict(trials=rounds,n=58,excluded=2,memory=memory)
        pairs[tag] = dict(engine=engine,**aggregate({tag:panel})[tag])
    _check(pairs["base"]["engine"]!=pairs["head"]["engine"] and
           pairs["base"]["identity"]==pairs["head"]["identity"],"changed object observations")
    return pairs


def run(base,head,rounds):
    _check(rounds>=4 and rounds%4==0,"expected full groups")
    samples = []
    for i in range(rounds):
        row = dict(reverse=bool(i&2),headFirst=bool(i&1))
        cmd = [sys.executable,"-B","-E","-c",_COLLECT,"reverse" if row["reverse"] else "forward",
               "memory" if i==0 else "time"]
        arms = [("base",base),("head",head)]
        for tag,root in arms[::-1] if row["headFirst"] else arms:
            row[tag] = json.loads(subprocess.check_output(cmd,cwd=root.resolve(),timeout=90))
        samples.append(row)
    return dict(samples=samples,stats=summarize(samples))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("head",type=Path)
    parser.add_argument("--rounds",type=int,default=16)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    result = run(args.base,args.head,args.rounds)
    with args.out.open("xb") as file:
        file.write(gzip.compress(_json(result),mtime=0))
    print(_json(result["stats"]).decode().strip())
