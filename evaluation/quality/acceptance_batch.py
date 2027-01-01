"""End-to-end API timing on 96 different source locations, including distinct policies."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector,Request
from jstring.review import review
from jstring.review_context import context_json
from .atlas import _hash
from .replay import _check,_json
from .scaling import HERE,digest,read

ROOT = HERE/"results"/"acceptance_batch"
FACT = "text_acceptance"
FILE = "Pad.py"
COUNT = 96


def _inputs(edited=False):
    data = bytearray()
    sites = []
    for i in range(COUNT):
        day = "gold" if edited and i%8==0 else "red"
        data.extend((f"def studio{i}(choice):\n"
                     f'    note = "{day}" if choice else "blue"\n'
                      "    draw(note)\n\n").encode())
        start = data.rindex(b"note")
        sites.append((start,start+4))
    return bytes(data),sites


def _opts(i):
    return dict(relation="different",
                actual=dict(kind="counted",pattern=f"^(red|blue|sun{i}){{1,5}}$"),
                expected=dict(kind="counted",pattern=f"^(gold|blue|sky{i}){{1,4}}$"))


def _marks(data,sites):
    def node(a,b):
        return dict(text=data[a:b].decode(),range=dict(byteOffset=dict(start=a,end=b)))
    return [dict(file=FILE,ruleId="drawing",**node(a-5,b+1),metaVariables=dict(single={"X":node(a,b)}))
            for a,b in sites]


def workloads():
    base,original = _inputs()
    src,sites = _inputs(True)
    after,before = _marks(src,sites),_marks(base,original)
    def paired():
        p=review({FILE:base},{FILE:src},after,before_records=before,facts=FACT,captures="X",contract=_opts(0))
        return p,context_json(p,queue="text-acceptance").decode()
    def group(size):
        jobs=[Request(FILE,a,b,FACT,_opts(i%size)) for i,(a,b) in enumerate(sites)]
        def run():
            return [v.to_dict() for v in Inspector({FILE:src}).decide_many(jobs)]
        return run
    return {"paired":paired,"shared":group(1),"mixed":group(4),"distinct":group(COUNT)}


def _check_answers(k, answer):
    if k == "paired":
        report,_=answer
        _check(len(report["items"])==COUNT and all(
            "before" in item and "after" in item and all(
            item[side]["facts"][FACT]["complete"] for side in ("before","after"))
            for item in report["items"]), "incomplete paired measurement")
    else:
        _check(len(answer)==COUNT and all(r["reason"]=="solved" and
               r["answer"]["facts"][FACT]["disputed"]==[1] for r in answer), "incomplete batch measurement")
    return _hash(answer)


def run():
    jobs=workloads()
    refs = {name:_check_answers(name,fn()) for name,fn in jobs.items()}
    times=defaultdict(list)
    for i in range(3):
        for name in (list(jobs) if i%2==0 else list(reversed(jobs))):
            start=perf_counter_ns()
            answers=jobs[name]()
            times[name].append(perf_counter_ns()-start)
            _check(_check_answers(name,answers)==refs[name],"unstable results")
    return dict(script=digest(Path(__file__)),locations=COUNT,engine=engine_digest(),answers=refs,samplesNs=times)


def observations(root=ROOT):
    reference=None
    engines={}
    results={}
    for group in ("linux","windows"):
        prior,updated=(read(root/f"{group}-{name}.json") for name in ("before","after"))
        for x in (prior,updated):
            _check(x["locations"]==COUNT and x["script"]==digest(Path(__file__)) and
                   x["answers"].keys()==x["samplesNs"].keys()=={"paired","shared","mixed","distinct"} and
                   all(len(ms)==3 and all(type(t) is int and t>0 for t in ms) for ms in x["samplesNs"].values()),
                   "different workloads")
            if reference is None:
                reference = x["answers"]
            _check(x["answers"]==reference, "different decisions, witnesses or context")
        engines[group]=(prior["engine"],updated["engine"])
        results[group]={k:tuple(median(x["samplesNs"][k]) for x in (prior,updated)) for k in prior["answers"]}
    _check(engines["linux"]==engines["windows"] and len(set(engines["linux"]))==2,"different measured engines")
    return results


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path)
    args=p.parse_args()
    if args.capture:
        with args.capture.open("xb") as f:
            f.write(_json(run()))
    else:
        print(observations())
