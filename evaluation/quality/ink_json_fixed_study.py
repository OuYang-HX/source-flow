"""Independently replace the non-matching C selector. Replay all other positions."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from evaluation.cwe import experiment
from evaluation.cwe.replay import engine_digest
from jstring.review_context import context_json
from . import atlas, branch_probe, ink_json_study as base
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"ink_json_fixed"
MODELS,tasks = base.MODELS,base.tasks
C_RULE = b"""id: call-c
language: C
severity: info
message: Observe one positional input
rule:
  pattern:
    context: 'void test(void){ $F($X); }'
    selector: call_expression
"""
CONTROL = "void send(int x){ post(x); } int f(int a){ return foo(a)+step(3); }"


def register():
    return dict(original=base.register(),script=digest(Path(__file__)),
                previous=digest(base.ROOT/"checks.json"),rule=sha256(C_RULE).hexdigest())


def scan(files,rule):
    exe = shutil.which(os.environ.get("AST_GREP","ast-grep"))
    _check(exe and subprocess.check_output([exe,"--version"],timeout=15,text=True).strip()=="ast-grep 0.51.4",
           "expected ast-grep 0.51.4")
    out = {key:[] for key,_ in files.values()}
    with TemporaryDirectory() as folder:
        cfg = Path(folder)/"context.yml"
        work = Path(folder)/"drawings"
        work.mkdir()
        cfg.write_bytes(rule)
        for path,(_,src) in files.items():
            (work/path).write_bytes(src)
        result = subprocess.run([str(Path(exe).resolve()),"scan","--rule",str(cfg),"--threads","1",
                    "--json=stream","--no-ignore","global","--no-ignore","parent","."],
                    cwd=work,capture_output=True,check=True,timeout=60)
    for line in result.stdout.splitlines():
        q = json.loads(line)
        _check(q["language"]=="C" and q["ruleId"]=="call-c" and q["severity"]=="info","unexpected selector")
        key,raw = files[q["file"].replace("\\","/").removeprefix("./")]
        a,b = experiment._span(q,raw)
        lo,hi = experiment._span(q["metaVariables"]["single"]["X"],raw)
        out[key].append([a,b,lo,hi])
    return {k:sorted(v) for k,v in out.items()}


def positions():
    before = read(base.ROOT/"checks.json")
    old = branch_probe.load(base.ROOT/"replies.json.gz",before["raw"])["hits"]
    control = {"Other.c":("control",CONTROL.encode())}
    prior = (base.ROOT/"calls.yml").read_bytes().split(b"---\n",1)[0]
    _check(not scan(control,prior)["control"],"prior C control changed")
    hits = scan(control,C_RULE)["control"]
    _check([(CONTROL[a:b],CONTROL[lo:hi]) for a,b,lo,hi in hits]==
           [("post(x)","x"),("foo(a)","a"),("step(3)","3")],"wrong C control captures")
    files = {f"Page{i}.c":(k,c["source"].encode()) for i,(k,c) in enumerate(tasks().items()) if c["language"]=="c"}
    _check(len(files)==50 and all(not old[k] for k,_ in files.values()),"different C baseline")
    start = perf_counter_ns()
    new = scan(files,C_RULE)
    return {**old,**new},perf_counter_ns()-start


def _collect(hits):
    answers,times = {},Counter()
    for k,c in tasks().items():
        target = base.panel.position(c)
        if target not in hits[k]:
            continue
        start = perf_counter_ns()
        report = base.panel._review(c,target)
        one = perf_counter_ns()
        plain = context_json(report)
        two = perf_counter_ns()
        filtered = context_json(report,queue=base.QUEUE)
        times.update(review=one-start,plain=two-one,queue=perf_counter_ns()-two)
        answers[k] = dict(report=report,plain=len(plain),size=len(filtered),queue=json.loads(filtered)["queue"])
    return dict(hits=hits,answers=answers),dict(times)


def capture(folder,reuse=None):
    folder.mkdir(parents=True,exist_ok=False)
    if reuse is None:
        hits,time = positions()
    else:
        checks = read(reuse/"checks.json")
        _check(checks["registration"]==register(),"different positions")
        hits,time = branch_probe.load(reuse/"replies.json.gz",checks["raw"])["hits"],0
    packet,times = _collect(hits)
    scores = base.score(packet)
    (folder/"calls.yml").write_bytes(C_RULE+b"---\n"+(base.ROOT/"calls.yml").read_bytes().split(b"---\n",1)[1])
    atlas._save(folder/"checks.json",dict(engine=engine_digest(),registration=register(),timesNs=dict(times,locateC=time),
                raw=branch_probe.save(folder/"replies.json.gz",packet),scores=atlas._hash(scores)))
    (folder/"layer.json").write_bytes(base.layer(scores))
    print(dict(scores["scan"]["totals"]))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    rest = (base.ROOT/"calls.yml").read_bytes().split(b"---\n",1)[1]
    _check(checks["registration"]==register() and (folder/"calls.yml").read_bytes()==C_RULE+b"---\n"+rest,
           "changed contracts or selectors")
    packet = branch_probe.load(folder/"replies.json.gz",checks["raw"])
    old = branch_probe.load(base.ROOT/"replies.json.gz",read(base.ROOT/"checks.json")["raw"])["hits"]
    _check(all(c["language"]=="c" or old[k]==packet["hits"][k] for k,c in tasks().items()),"unrelated hit changed")
    scores = base.score(packet)
    _check(checks["scores"]==atlas._hash(scores) and (folder/"layer.json").read_bytes()==base.layer(scores),
           "changed grading")
    return scores


if __name__=="__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path,required=True)
    p.add_argument("--reuse",type=Path)
    args = p.parse_args()
    capture(args.capture,args.reuse)
