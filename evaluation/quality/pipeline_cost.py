"""End-to-end scan and annotation timings for immutable two-file Java drawings.

The driver invokes only the installed scanner and the trusted Python package.
Fixture directories are data. No Java source is executed, loaded or compiled.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from itertools import permutations
import json
import math
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector
from .replay import _check, _json

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT/"examples"/"dataflow"
RULE = EXAMPLE/"width.yml"
SIZES = (1,10,50)
EXPECTED = {"fixed":(4,4,4),"mirrored":(7,7,7),"saved":(3,3,3),"bounded":(None,3,10)}
FACTS = "state,constraints"
SCANNER = "ast-grep 0.51.4"


def _sha(data):
    return sha256(data).hexdigest()


def fixture(pairs):
    templates = {k:(EXAMPLE/(k+".java")).read_bytes() for k in ("Panel","Layout")}
    rows = {}
    for i in range(pairs):
        package = f"ui{i:04}"
        for name,code in templates.items():
            _check(code.count(b"package ui;")==1,"expected independent two-file package")
            rows[f"src/{package}/{name}.java"] = code.replace(b"package ui;",f"package {package};".encode())
    return rows


def registration(rounds):
    _check(rounds>=6 and rounds%6==0,"complete blocks of six size permutations required")
    workloads = {}
    for n in SIZES:
        sources = fixture(n)
        workloads[str(n)] = dict(files=len(sources),bytes=sum(map(len,sources.values())),
                                  lines=sum(len(x.splitlines()) for x in sources.values()),
                                  captures=n*len(EXPECTED),digest=_sha(_json({k:_sha(v) for k,v in sources.items()})))
    return dict(scanner=SCANNER,threads=1,rule=_sha(RULE.read_bytes()),workloads=workloads,
                expectations=EXPECTED,facts=FACTS,rounds=rounds,engine=engine_digest(),
                ranks=["median","p95-nearest"],timing="ns",sequential=True)


def _validate(rows,sources):
    """Keep every expected position, check both the unknown and the proven component."""
    answers,positions = {},{}
    for item in rows:
        file = item["file"].replace("\\","/").removeprefix("./")
        _check(file in sources and file.endswith("/Panel.java") and item["ruleId"]=="ui-width",
               "different file or selector")
        cap = item["metaVariables"]["single"]["WIDTH"]
        selection = cap["range"]["byteOffset"]
        start,end = selection["start"],selection["end"]
        result = item["analysis"]
        _check(sources[file][start:end]==cap["text"].encode() and result["file"]==file
               and result["byteOffset"]==selection and result["language"]=="java",
               "wrong capture or selection")
        tag = result["scope"][-1]
        key = file+"#"+tag
        _check(key not in answers and tag in EXPECTED,"unknown or repeated method")
        state,limits = [result["facts"][k] for k in ("state","constraints")]
        value,lo,hi = EXPECTED[tag]
        _check(state["complete"]==(value is not None) and state.get("value")==value and
               limits["complete"] and limits["interval"]==dict(lower=lo,upper=hi),
               "incorrect or overconfident value")
        answers[key] = result
        positions.setdefault(file,[]).append((start,end))
    _check(set(answers)=={f+"#"+k for f in sources if f.endswith("/Panel.java") for k in EXPECTED},
           "missing result")
    return answers,positions


def _inspect(sources,positions,prior=None):
    begin = perf_counter_ns()
    view = prior if prior is not None else Inspector(sources)
    answers = {k:view.at_many(k,spans,facts=FACTS) for k,spans in positions.items()}
    elapsed = perf_counter_ns()-begin
    indexed = {f+"#"+r["scope"][-1]:r for f,values in answers.items() for r in values}
    return view,elapsed,indexed


def _measure(root,exe,sources):
    env = dict(os.environ,PYTHONPATH=str(ROOT),PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
    scan = [exe,"scan","--rule",str(RULE),"--json=stream","--threads","1",
            "--no-ignore","global","--no-ignore","parent","src"]
    call = [sys.executable,"-B","-P","-m","jstring","annotate","--capture","WIDTH","--facts",FACTS,*sources]
    start = perf_counter_ns()
    captured = subprocess.check_output(scan,cwd=root,env=env,timeout=90)
    middle = perf_counter_ns()
    raw = subprocess.check_output(call,input=captured,cwd=root,env=env,timeout=90)
    end = perf_counter_ns()
    # Keep correctness and the in-process measurements outside the CLI clock.
    rows = [json.loads(line) for line in raw.splitlines() if line]
    before = [json.loads(line) for line in captured.splitlines() if line]
    _check([{k:v for k,v in r.items() if k!="analysis"} for r in rows]==before,
           "annotation changed an input record")
    answers,positions = _validate(rows,sources)
    view,first,a = _inspect(sources,positions)
    _,warm,b = _inspect(sources,positions,view)
    _check(a==b==answers,"different in-memory or repeated response")
    return dict(scan=middle-start,annotate=end-middle,total=end-start,first=first,repeat=warm,
                answers=_sha(_json(answers)),captures=len(rows),inputBytes=len(captured),outputBytes=len(raw))


def _startup(root):
    env = dict(os.environ,PYTHONPATH=str(ROOT),PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
    start = perf_counter_ns()
    subprocess.check_output([sys.executable,"-B","-P","-c","from jstring.cli import main"],
                            cwd=root,env=env,timeout=90)
    return perf_counter_ns()-start


def _stats(ns):
    _check(ns and all(type(t) is int and t>0 for t in ns),"invalid timings")
    return dict(n=len(ns),medianMs=round(median(ns)/1e6,3),
                p95Ms=round(sorted(ns)[math.ceil(.95*len(ns))-1]/1e6,3))


def summarize(packet):
    spec,series = packet["registration"],packet["trials"]
    _check(len(series)==spec["rounds"] and spec["rounds"]>=6 and spec["rounds"]%6==0,"incomplete trial")
    arms = list(permutations(SIZES))
    _check(all(tuple(row["order"])==arms[i%6] and row["sizes"].keys()==spec["workloads"].keys()
               for i,row in enumerate(series)),"different order or size set")
    result = {"pythonImport":_stats([r["startup"] for r in series])}
    for tag,w in spec["workloads"].items():
        rows = [r["sizes"][tag] for r in [packet["cold"],*series]]
        _check(len({r["answers"] for r in rows})==1 and all(r["captures"]==w["captures"] and
               r["scan"]+r["annotate"]==r["total"] and 0<r["inputBytes"]<r["outputBytes"] for r in rows),
               "invalid timing split, count or observation")
        result[tag] = dict(answers=rows[0]["answers"],
                           **{dim:_stats([r[dim] for r in rows[1:]]) for dim in
                              ("scan","annotate","total","first","repeat")})
    return result


def run(exe,out,rounds):
    tool = shutil.which(exe)
    _check(tool and subprocess.check_output([tool,"--version"],text=True,timeout=15).strip()==SCANNER,
           "expected "+SCANNER)
    exe = str(Path(tool).resolve())
    spec = registration(rounds)
    out.mkdir(parents=True)
    (out/"registration.json").write_bytes(_json(spec))
    report = dict(registration=spec,python=platform.python_version(),system=platform.system(),trials=[])
    with TemporaryDirectory() as folder:
        roots,panels = {},{}
        for size in SIZES:
            root = roots[size] = Path(folder)/str(size)
            panels[size] = fixture(size)
            for name,code in panels[size].items():
                p = root/name
                p.parent.mkdir(exist_ok=True,parents=True)
                p.write_bytes(code)
        orders = list(permutations(SIZES))
        for i in range(-1,rounds):
            order = SIZES if i<0 else orders[i%6]
            row = dict(order=order,sizes={},startup=_startup(roots[1]))
            for size in order:
                row["sizes"][str(size)] = _measure(roots[size],exe,panels[size])
            if i==-1:
                report["cold"] = row
            else:
                report["trials"].append(row)
            with (out/"groups.jsonl").open("ab") as stream:
                stream.write(json.dumps(row,sort_keys=True).encode()+b"\n")
    _check(registration(rounds)==spec,"changed benchmark")
    report["summary"] = summarize(report)
    (out/"observed.json").write_bytes(_json(report))
    return report["summary"]


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--rounds",type=int,default=24)
    parser.add_argument("--ast-grep",default=os.environ.get("AST_GREP","ast-grep"))
    args = parser.parse_args()
    print(_json(run(args.ast_grep,args.out,args.rounds)).decode().strip())
