"""Re-evaluate one locked PR panel on two source snapshots, without rescanning."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tarfile

from . import pr_scale as p

ROOT = Path(__file__).parent/"results"/"scaling"
ARCHIVE = "4f3419f344260c7d5068d60b83d894dc94d0f515ff82b4070f9a1acee7befc6a"
BASE_REPORT = "cc74ce34b2dab5d5c6d62e7ee2fb083166fe3cb4617fd124c0f0f910d80187a4"
_INNER = r"""
from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_pages
from pathlib import Path
import importlib.util
import json
import sys
import tarfile

# This helper is part of the benchmark, never a module from the source inputs.
spec = importlib.util.spec_from_file_location("panel", sys.argv[1])
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
with tarfile.open(sys.argv[2]) as tar:
    hits = json.load(tar.extractfile("result/first/hits.json"))
snapshot = p._work(p.inputs(), hits)
engine = engine_digest()
rows = []
for step in p.schedule():
    r,key,rev = step
    if r >= 0 and r//2 != int(sys.argv[3]):
        continue
    item,times = p._call(p._args(snapshot,key,rev,"paired"),review,context_pages)
    rows.append(dict(step=step,ns=times,raw=p._sha(p._raw(item))))
p._check(engine_digest()==engine,"changed measurement engine")
print(json.dumps(dict(engine=engine,rows=rows)))
"""


def archive():
    source = ROOT/"pr-scale.tar.gz"
    p._check(p._sha(source.read_bytes())==ARCHIVE,"altered PR registration")
    with tarfile.open(source) as tar:
        def read(key):
            return json.load(tar.extractfile("result/first/"+key+".json"))
        env = read("environment")
        p._check(env["engine"]==p.BASE and env["protocol"]==p._sha(Path(p.__file__).read_bytes()),
                 "changed PR driver")
        p._check(p._bytes(read("manifest"))==p._bytes(p.manifest()),"changed inputs")
        source_data = p.inputs()
        for cell,matches in read("hits").items():
            p._check_scan(source_data,cell,matches)
        times = [json.loads(r) for r in tar.extractfile("result/first/timings.ndjson")]
        summary = p._grades(source_data,read("answers"),times,read("mapped"),read("profiles"))
        p._check(p._sha(p._bytes(summary))==BASE_REPORT and p._bytes(summary)==p._bytes(read("summary")),
                 "changed PR baseline")
        return {tuple(t["step"]):t["raw"] for t in times}


def plan():
    # Two opposite orders per subprocess, one warmup pass per invocation.
    # There are 21 groups and consequently one extra base-first group.
    return [(i,list(("base","head")[::(-1 if i%2 else 1)])) for i in range(p.ROUNDS//2)]


def summarize(pairs):
    truth = archive()
    times = {(k,cell):[] for cell in p.CELLS for k in ("base","head")}
    engines = {}
    for (index,order),group in zip(plan(),pairs,strict=True):
        p._check(group["order"]==order and group["index"]==index,"changed PR order")
        for arm in order:
            packet = group[arm]
            p._check(engines.setdefault(arm,packet["engine"])==packet["engine"],"unstable PR version")
            steps = [s for s in p.schedule() if s[0]<0 or s[0]//2==index]
            for s,item in zip(steps,packet["rows"],strict=True):
                p._check(s==item["step"] and item["raw"]==truth[tuple(s)],"different result, stats or pending pages")
                t = item["ns"]
                p._check(t["combined"]==t["review"]+t["pages"] and min(t.values())>0,"bad clocks")
                if s[0]>=0:
                    times[arm,s[1]].append(t["combined"])
    p._check(engines["base"]==p.BASE and engines["head"]!=p.BASE,"expected a different measured tree")

    def metric(ns):
        p._check(len(ns)==p.ROUNDS,"changed number of observations")
        q = p._q(ns)
        return dict(n=len(ns), medianMs=round(q["median"]/1e6,3), p95Ms=round(q["p95"]/1e6,3))

    def compare(a,b):
        return dict(base=metric(a),head=metric(b),
                    faster=sum(y<x for x,y in zip(a,b,strict=True)),
                    medianRatio=round(median(x/y for x,y in zip(a,b,strict=True)),4))
    cells = {key:compare(times["base",key],times["head",key]) for key in p.CELLS}
    sizes = {}
    for n in p.SIZES:
        totals = [[sum(row) for row in zip(*(times[arm,key] for key in p.CELLS
                                             if key.startswith(str(n)+"/")),strict=True)]
                  for arm in ("base","head")]
        sizes[str(n)] = compare(*totals)
    return dict(engines=engines,cells=cells,sevenEdits=sizes,measured=len(p.CELLS)*p.ROUNDS)


def run(base,head,out):
    archive()
    pairs = []
    roots = dict(base=base,head=head)
    with out.open("xb") as stream, gzip.GzipFile(fileobj=stream,filename="",mode="wb",mtime=0) as compressed:
        for index,order in plan():
            group = dict(index=index,order=order)
            for name in order:
                argv = [sys.executable,"-B","-E","-c",_INNER,str(Path(p.__file__).resolve()),
                        str((ROOT/"pr-scale.tar.gz").resolve()),str(index)]
                group[name] = json.loads(subprocess.check_output(argv,cwd=roots[name],timeout=120))
            pairs.append(group)
            compressed.write(p._raw(group)+b"\n")
    return summarize(pairs)


def verify(out):
    with gzip.open(out,"rb") as file:
        return summarize([json.loads(r) for r in file])


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--compare",nargs=2,type=Path)
    args = cli.parse_args()
    result = run(*args.compare,args.out) if args.compare else verify(args.out)
    print(json.dumps(result,indent=2,sort_keys=True))
