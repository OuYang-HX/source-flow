"""Balanced, fresh-process receiver replay. Run only with two trusted project trees."""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys

from . import receiver_sanity as sanity, receiver_transfer as transfer


def _run(root, reverse, second):
    sys.path.insert(0,str(root.resolve()))
    import jstring
    location = Path(jstring.__file__).resolve().parent
    sanity.check(location==(root/"jstring").resolve(),"wrong engine tree")
    engine = sanity.engine_digest(location)
    results = {}
    panels = [("transfer",transfer),("sanity",sanity)]
    for name,panel in panels[::-1] if second else panels:
        data = panel.measure(engine,reverse)
        sanity.check(not data["changes"],"different repeated call results")
        results[name] = dict(answers=data["answerDigest"],grades=data["scores"]["totals"],
                             ns=data["ns"],manifest=data["manifest"])
    return dict(engine=engine,panels=results,reverse=reverse,second=second)


def _schedule(i):
    # Both arms start in a new process. Exchange the first panel and direction
    # independently of which version is launched first.
    return bool(i&1),bool(i&2),bool(i&4)


def _times(items):
    groups = {"first":[],"later":[],"repeat":[]}
    for data in items.values():
        setup,query,repeat = (data[k] for k in (("setup","query","repeat") if "query" in data
                                              else ("setupNs","queryNs","repeatNs")))
        sanity.check(query>0 and repeat>0 and (setup is None or setup>0),"invalid sample")
        groups["later" if setup is None else "first"].append(query+(setup or 0))
        groups["repeat"].append(repeat)
    return groups


def summarize(samples):
    sanity.check(samples and len(samples)%8==0,"expected balanced blocks of eight")
    result = {}
    for label in ("base","head"):
        runs = [sample[label] for sample in samples]
        engine = runs[0]["engine"]
        for i,(pair,run) in enumerate(zip(samples,runs,strict=True)):
            sanity.check(_schedule(i)==(pair["headFirst"],run["reverse"],run["second"])
                         and run["engine"]==engine,"changed order or engine")
        group = result[label] = dict(engine=engine)
        for name,module in (("transfer",transfer),("sanity",sanity)):
            raw = [r["panels"][name] for r in runs]
            ids = {q["id"] for row in module.panel() for q in row["queries"]}
            first = raw[0]
            sanity.check(all(r["manifest"]==module.MANIFEST and r["answers"]==first["answers"]
                             and r["grades"]==first["grades"] and r["ns"].keys()==ids for r in raw),
                         "different responses between runs")
            series = [_times(r["ns"]) for r in raw]
            stats = group[name] = dict(answers=first["answers"],grades=first["grades"])
            for phase in ("first","later","repeat"):
                rows = [sorted(row[phase]) for row in series]
                length = len(rows[0])
                sanity.check(length and all(len(row)==length for row in rows),"different cohort sizes")
                pos = math.ceil(.95*length)-1
                stats[phase] = dict(perRun=length,medianUs=round(median(median(row) for row in rows)/1000,3),
                                    p95Us=round(median(row[pos] for row in rows)/1000,3),
                                    maximumUs=max(row[-1] for row in rows)/1000)
    return result


def compare(left,right,rounds):
    sanity.check(rounds>0 and rounds%8==0,"expected blocks of eight")
    samples = []
    for i in range(rounds):
        head_first,backward,second = _schedule(i)
        row = dict(headFirst=head_first)
        arms = [("base",left),("head",right)]
        for key,root in arms[::-1] if head_first else arms:
            script = [sys.executable,"-B","-m","evaluation.quality.invocation_cost",
                      "--tree",str(root),"--direction",str(int(backward)),"--second",str(int(second))]
            row[key] = json.loads(subprocess.check_output(script))
        samples.append(row)
    return dict(stats=summarize(samples),samples=samples)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--tree",type=Path)
    cli.add_argument("--direction",type=int,choices=(0,1))
    cli.add_argument("--second",type=int,choices=(0,1))
    cli.add_argument("--trees",type=Path,nargs=2)
    cli.add_argument("--rounds",type=int,default=16)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    if args.tree and args.direction is not None and args.second is not None:
        sys.stdout.buffer.write(sanity.encode(_run(args.tree,bool(args.direction),bool(args.second))))
    elif args.trees and args.out:
        packet = compare(*args.trees,args.rounds)
        with args.out.open("xb") as file:
            file.write(gzip.compress(sanity.encode(packet),mtime=0))
        print(json.dumps(packet["stats"]))
    else:
        cli.error("supply --trees and --out")
