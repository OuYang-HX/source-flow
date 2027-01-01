"""Batched PR work with identical and disjoint intervals under multiple contracts."""
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import tracemalloc

from evaluation.cwe.replay import engine_digest
from jstring.review_plan import context_pages
from . import atlas, ink_route_study as route, ink_json_study as captions
from .mixed_review_study import independent, together, signature
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"overlap"
SCHEMAS = [route.SCHEMA,{"type":"object","minProperties":1},{"required":["ink","paper"]},
           {"properties":{"ink":{"enum":["gold","red"]}}}]
MODELS = ["json-syntax","json-object","json-first-last","json-duplicates"]


def _record(file,raw,text,rule,whole):
    a = raw.rindex(text.encode())
    b = a+len(text.encode())
    row = dict(file=file,text=text,ruleId=rule,range=dict(byteOffset=dict(start=a,end=b)))
    if not whole:
        point = dict(text="x",range=dict(byteOffset=dict(start=a+5,end=b-1)))
        row["metaVariables"] = dict(single=dict(X=point))
    return row


def case(kind,overlap):
    new,old,base,head = [],[],{},{}
    if kind=="objects":
        plan = {"brush"+str(i):dict(fact="value_schema",match=True,queue="value-schema",
                  contract=dict(index=0,flow=route.FLOW,schema=s)) for i,s in enumerate(SCHEMAS)}
        rows = [c for group in route.groups().values() for c in group if c["language"]=="python"]
    else:
        plan = {"brush"+str(i):dict(fact="text_structure",capture="X",queue="text-structure",
                                         contract=dict(model=m)) for i,m in enumerate(MODELS)}
        rows = [c for c in captions.tasks().values() if c["language"]=="javascript"][:24]
    for index,c in enumerate(rows):
        file = "Sketch"+str(index)+Path(c["file"]).suffix
        src = c["source"]
        edit = (src.replace('"red"','""').replace('"gold"','"plum"') if kind=="objects" else
                src.replace("if (day)","if (!day)"))
        base[file],head[file] = src.encode(),edit.encode()
        _check(base[file]!=head[file],"expected a real edit")
        text = base[file][c["start"]:c["end"]].decode()
        for i,name in enumerate(plan):
            if overlap or index%4==i:
                old.append(_record(file,base[file],text,name,kind=="objects"))
                new.append(_record(file,head[file],text,name,kind=="objects"))
    _check(len(base)==24 and len(old)==len(new)==(96 if overlap else 24),"unexpected load")
    return base,head,old,new,plan


def register(work):
    base,head,old,new,plan = work
    return atlas._hash([[[k,v.decode()] for k,v in side.items()] for side in (base,head)]+[old,new,plan])


def _hash(batch):
    return dict(report=atlas._hash(batch),pages=atlas._hash([p.decode() if isinstance(p,bytes) else p
                                                             for p in context_pages(batch)]))


def collect():
    results = {}
    for kind in ("objects","text"):
        for overlap in (True,False):
            work = case(kind,overlap)
            baseline = signature(independent(work),work)
            warm = together(work)
            _check(signature(warm,work)==baseline,"different per-rule items")
            expected = _hash(warm)
            samples = []
            for _ in range(5):
                start = perf_counter_ns()
                result = together(work)
                samples.append(perf_counter_ns()-start)
                _check(_hash(result)==expected,"unstable batch")
                del result
            tracemalloc.start()
            result = together(work)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            _check(_hash(result)==expected,"unstable traced batch")
            counts = Counter()
            for group in warm["groups"]:
                for item in group["report"]["items"]:
                    for side in ("before","after"):
                        if side in item:
                            counts.update(v["comparison"] for v in item[side]["facts"].values())
            _check(sum(counts.values())==(192 if overlap else 48) and counts["absent"]>0
                   and counts["present"]>0,"missing report coverage")
            key = kind+("-overlap" if overlap else "-separate")
            results[key] = dict(inputs=register(work),baseline=baseline,**expected,counts=dict(counts),
                                samplesNs=samples,peakBytes=peak)
    return dict(engine=engine_digest(),script=digest(Path(__file__)),results=results)


def check(packets):
    first = None
    measurements = {}
    for name,packet in packets.items():
        _check(packet["script"]==digest(Path(__file__)),"changed workload")
        evidence = {}
        times = {}
        for key,r in packet["results"].items():
            samples = r["samplesNs"]
            _check(len(samples)==5 and all(type(v) is int and v>0 for v in samples) and r["peakBytes"]>0,
                   "missing measurements")
            times[key] = [median(samples),r["peakBytes"]]
            evidence[key] = {k:v for k,v in r.items() if k not in ("samplesNs","peakBytes")}
        if first is None:
            first = evidence
        _check(first==evidence,"changed inputs, decisions, evidence, queue or pages")
        measurements[name] = times
    return measurements


def observations():
    files = {f"{os}-{revision}":read(ROOT/f"{os}-{revision}.json") for os in ("linux","windows")
             for revision in ("before","after")}
    for revision in ("before","after"):
        _check(files["linux-"+revision]["engine"]==files["windows-"+revision]["engine"],"engine drift")
    return check(files)


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path)
    args = parser.parse_args()
    if args.capture:
        with args.capture.open("xb") as stream:
            stream.write(_json(collect()))
    else:
        print(observations())
