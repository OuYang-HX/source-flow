"""Measure the same scan, UTF-8 file reads and JSON records with a live Python process."""
from __future__ import annotations

import argparse
import io
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from . import pipeline_cost as p
from .replay import _check, _json


def _emit(view,raw):
    annotated = view.annotate(io.StringIO(raw.decode()),captures="WIDTH",facts=p.FACTS)
    return b"".join((json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n").encode() for r in annotated)


def _live(root,exe,sources):
    command = [exe,"scan","--rule",str(p.RULE),"--json=stream","--threads","1",
               "--no-ignore","global","--no-ignore","parent","src"]
    start = perf_counter_ns()
    captured = subprocess.check_output(command,cwd=root,timeout=90)
    middle = perf_counter_ns()
    code = {name:(root/name).read_bytes() for name in sources}
    view = p.Inspector(code)
    parsed = perf_counter_ns()
    data = _emit(view,captured)
    end = perf_counter_ns()
    repeat = _emit(view,captured)
    done = perf_counter_ns()
    _check(data==repeat and code==sources,"unstable repeated annotation or source")
    rows = [json.loads(line) for line in data.splitlines()]
    _check([{k:x for k,x in row.items() if k!="analysis"} for row in rows]==
           [json.loads(line) for line in captured.splitlines()],"different input records")
    answers,_ = p._validate(rows,sources)
    return dict(total=end-start,scan=middle-start,readParse=parsed-middle,query=end-parsed,
                annotate=end-middle,repeat=done-end,answers=p._sha(_json(answers)),captures=len(rows),
                inputBytes=len(captured),outputBytes=len(data))


def summarize(report):
    spec,rows = report["registration"],report["trials"]
    _check(len(rows)==spec["rounds"] and len(rows)>=12 and len(rows)%12==0,"expected blocks of twelve")
    orders = list(permutations(p.SIZES))
    for i,row in enumerate(rows):
        _check(tuple(row["order"])==orders[i%6] and row["liveFirst"]==bool(i//6%2)
               and row["groups"].keys()==spec["workloads"].keys(),"different order or population")
    result = {}
    for tag,work in spec["workloads"].items():
        pairs = [r["groups"][tag] for r in [report["warmup"],*rows]]
        answers = pairs[0]["cli"]["answers"]
        for pair in pairs:
            for name,trial in pair.items():
                _check(trial["answers"]==answers and trial["captures"]==work["captures"] and
                       trial["total"]==trial["scan"]+trial["annotate"] and
                       trial["outputBytes"]>trial["inputBytes"]>0,"different output or duration")
                if name=="live":
                    _check(trial["readParse"]+trial["query"]==trial["annotate"],"bad phase split")
        stats = result[tag] = dict(answers=answers)
        for arm in ("cli","live"):
            dims = ["scan","total","annotate"]
            if arm=="live":
                dims.extend(("readParse","query","repeat"))
            stats[arm] = {k:p._stats([pair[arm][k] for pair in pairs[1:]]) for k in dims}
    return result


def run(tool,out,rounds):
    exe = shutil.which(tool)
    _check(exe and subprocess.check_output([exe,"--version"],text=True,timeout=15).strip()==p.SCANNER,
           "unexpected scanner")
    exe = str(Path(exe).resolve())
    _check(rounds>=12 and rounds%12==0,"expected full twelve-pair blocks")
    spec = p.registration(rounds)
    out.mkdir(parents=True)
    (out/"registration.json").write_bytes(_json(spec))
    report = dict(registration=spec,python=platform.python_version(),system=platform.system(),trials=[])
    with TemporaryDirectory() as folder:
        roots,panels = {},{}
        for n in p.SIZES:
            roots[n] = Path(folder)/str(n)
            panels[n] = p.fixture(n)
            for name,code in panels[n].items():
                file = roots[n]/name
                file.parent.mkdir(parents=True,exist_ok=True)
                file.write_bytes(code)
        orders = list(permutations(p.SIZES))
        for i in range(-1,rounds):
            order = p.SIZES if i<0 else orders[i%6]
            first = i>=0 and bool(i//6%2)
            arms = [("cli",p._measure),("live",_live)]
            row = dict(order=order,liveFirst=first,groups={})
            for n in order:
                group = row["groups"][str(n)] = {}
                for arm,fn in arms[::-1] if first else arms:
                    group[arm] = fn(roots[n],exe,panels[n])
                _check(group["live"]["answers"]==group["cli"]["answers"],"different analysis")
            if i<0:
                report["warmup"] = row
            else:
                report["trials"].append(row)
            with (out/"groups.jsonl").open("ab") as stream:
                stream.write(json.dumps(row,sort_keys=True).encode()+b"\n")
    _check(p.registration(rounds)==spec,"changed measurement")
    report["summary"] = summarize(report)
    (out/"observed.json").write_bytes(_json(report))
    return report["summary"]


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rounds",type=int,default=24)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--ast-grep",default=os.environ.get("AST_GREP","ast-grep"))
    opts = cli.parse_args()
    print(_json(run(opts.ast_grep,opts.out,opts.rounds)).decode().strip())
