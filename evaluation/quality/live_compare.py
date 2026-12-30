"""Paired, source-only liveness study. See live_compare.md for the protocol."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import gc
import gzip
from hashlib import sha256
import importlib
from importlib import metadata, util
from itertools import permutations
import json
from math import ceil
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns, process_time_ns

from .live_fixtures import LANGUAGES, TIERS, PLAN, digest, encoded, require, sources
from .live_truth import graphs, expected, truth, rejection, INCOMPLETE


SCHEMA = "block-liveness-v1"
SOURCE = "b52eb23cd72bd0d6a630d68140e404434475c0dde7bbcefd5c30572c0f303ca4"
DIRECT = "2ba40c3e617727ee96d40df0e7d2150a1daa660f94c441ed27d2996ce6e68432"
ROUNDS = 24
ARMS = ("original","python","rust")
CHANNELS = ("public","kernel")


def schedule(arms=ARMS):
    """A complete permutation block repeated four times for three arms."""
    require(tuple(arms) in (ARMS,ARMS[:1]),"expected one or three arms")
    orders = list(permutations(arms))
    result = []
    for n in range(ROUNDS):
        # The two rotations run independently of arm identity.
        start = (n+n//6)%3
        result.append(dict(round=n+1, arms=list(orders[n%len(orders)]),
                           tiers=list(TIERS[start:]+TIERS[:start]),
                           languages=list(LANGUAGES[::1 if (n//6)%2==0 else -1]),
                           channels=list(CHANNELS[::1 if (n+n//6)%2==0 else -1])))
    return result


def stats(values):
    data = sorted(values)
    require(len(data)==ROUNDS,"all rounds required")
    return dict(n=len(data),median=median(data),p95=data[ceil(.95*len(data))-1])


def _hash_file(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def engine():
    import jstring
    base = Path(jstring.__file__).parent
    table = {p.relative_to(base).as_posix():_hash_file(p) for p in sorted(base.rglob("*.py"))}
    return dict(version=jstring.__version__, sourceDigest=digest(table),
                modules=len(table), liveness=table["liveness.py"], inspection=table["inspection.py"])


def environment():
    return dict(python=list(sys.version_info[:3]),implementation=sys.implementation.name,
                grammar=metadata.version("tree-sitter"),gc=list(gc.get_threshold()),
                hashSeedZero=os.environ.get("PYTHONHASHSEED")=="0",
                singleCore=len(os.sched_getaffinity(0))==1 if hasattr(os,"sched_getaffinity") else None)


def _write(path, value):
    data = encoded(value)+b"\n"
    if path.suffix==".gz":
        data = gzip.compress(data,compresslevel=6,mtime=0)
    with path.open("xb") as stream:
        stream.write(data)


def _read(path):
    data = path.read_bytes()
    if path.suffix==".gz":
        data = gzip.decompress(data)
    value = json.loads(data)
    require(data==encoded(value)+b"\n","noncanonical record")
    return value


def _record(folder, name, value):
    _write(folder/name,value)
    return digest(value)


def _metadata():
    raw = sources()
    stress = [[x["case"],digest(x),digest(expected(x))] for x in graphs()]
    require(digest(raw)==SOURCE and digest(stress)==DIRECT,"inventory drift")
    return dict(schema=SCHEMA, version="0.31.0", sources=SOURCE, graphs=DIRECT,
                sizes={k:dict(files=len(LANGUAGES),
                              functions=sum(len(s["ranges"]) for s in raw if s["tier"]==k),
                              bytes=sum(len(s["source"].encode()) for s in raw if s["tier"]==k))
                       for k in (*TIERS,"guard")}, direct=stress,
                plan={k:list(v) for k,v in PLAN.items()}, referenceSchedule=schedule(ARMS[:1]),
                pairedSchedule=schedule())


def register(folder):
    where = Path(folder)
    where.mkdir()
    manifest = _metadata()
    package = engine()
    require(package["version"]==manifest["version"],"expected registered 0.31.0 engine")
    _write(where/"sources.json.gz",sources())
    _write(where/"protocol.json",manifest)
    _write(where/"engine.json",package)
    return dict(protocol=digest(manifest), engine=package, sizes=manifest["sizes"])


def _check(folder, *, loaded=False):
    meta = _read(folder/"protocol.json")
    require(meta==_metadata(), "protocol mismatch")
    require(digest(_read(folder/"sources.json.gz"))==SOURCE,"sources mismatch")
    package = _read(folder/"engine.json")
    if loaded:
        require(engine()==package,"base engine differs from registration")
    return digest(meta),package


def _sites(s, extra=False):
    spans = [(r["start"],r["end"]) for r in s["ranges"]]
    if extra:
        left,right = spans[0]
        spans.extend([spans[0],(left+1,right-1)])
    return spans


def _location(row,s,span):
    require(row["file"]==s["file"] and row["language"]==s["language"] and row["line"]==span["line"]
            and row["byteOffset"]=={"start":span["start"],"end":span["end"]}, "inexact public selection")


def _slots(s, scene, symbols, graph):
    block_kinds = Counter(x["kind"] for x in graph["blocks"])
    names = Counter(x["name"] for x in symbols["symbols"])
    events = sum(len(x["reads"])+len(x["writes"]) for x in symbols["symbols"])
    if s["tier"]!="guard":
        require(symbols["complete"] and graph["complete"],"core source unexpectedly unsupported")
        if scene=="weave":
            require(block_kinds["branch"] and block_kinds["loop"],"missing loop or test")
        if scene=="palette":
            expected_count = 1 if s["language"]=="python" else 2 if s["language"]=="java" else 3
            require(names["tone"]==expected_count,"unexpected lexical identity")
    else:
        require(not symbols["complete"] or not graph["complete"], "guard did not abstain")
    return dict(scene=scene, symbols=len(symbols["symbols"]), blocks=len(graph["blocks"]),
                edges=len(graph["edges"]), events=events, blockKinds=dict(block_kinds),
                sameSpelling=names["tone"], unknown=symbols["reasons"]+graph["reasons"])


def _inspect(s, facts, *, extra=False):
    from jstring import Inspector
    return Inspector({s["file"]:s["source"]}).at_many(s["file"], _sites(s,extra), facts=facts)


def build_reference():
    """Full public query, direct computation and separate path oracle."""
    from jstring.liveness import liveness
    reference = {}
    for s in sources():
        pairs = _inspect(s,("symbols","control"))
        public = _inspect(s,"flow",extra=s["tier"]=="guard")
        captured, summary = [],[]
        for where, pair, result in zip(s["ranges"],pairs,public[:len(pairs)],strict=True):
            _location(pair,s,where)
            _location(result,s,where)
            bindings,graph = pair["facts"]["symbols"],pair["facts"]["control"]
            summary.append(_slots(s,where["scene"],bindings,graph))
            before = digest([bindings,graph])
            answer = liveness(bindings,graph)
            require(before==digest([bindings,graph]),"baseline modified input")
            oracle = (truth(bindings,graph) if s["tier"]!="guard"
                      else rejection(bindings,graph,INCOMPLETE))
            require(encoded(answer)==encoded(oracle)==encoded(result["facts"]["flow"]),
                    "public, direct and independent answers differ")
            captured.append([bindings,graph])
        if s["tier"]=="guard":
            require(len(public)==5 and public[-2]==public[0] and public[-1]["facts"]["flow"]["complete"] is False,
                    "guard duplicate or non-node answered unexpectedly")
        else:
            require(len(public)==len(captured), "unexpected public rows")
        reference[_key(s)] = dict(pairs=captured,public=public,shape=summary)
    for problem in graphs():
        out = liveness(problem["symbols"],problem["graph"])
        require(encoded(out)==encoded(expected(problem)), "direct boundary disagreement")
    return reference


def _key(s):
    return s["tier"]+"/"+s["language"]


@contextmanager
def install(function):
    """Temporarily change both the defining and consuming module bindings."""
    kernel = importlib.import_module("jstring.liveness")
    client = importlib.import_module("jstring.inspection")
    former = kernel.liveness,client.liveness
    require(former[0] is former[1],"unexpected entry binding")
    kernel.liveness = client.liveness = function
    try:
        yield
    finally:
        kernel.liveness,client.liveness = former


def _same(a,b):
    # JSON-equivalent tuples and lists, and Python-equal booleans and ints,
    # are deliberately distinct. Object key order is immaterial.
    if type(a) is not type(b):
        return False
    if type(b) is dict:
        return a.keys()==b.keys() and all(_same(a[k],x) for k,x in b.items())
    if type(b) is list:
        return len(a)==len(b) and all(_same(x,y) for x,y in zip(a,b))
    return a==b


def _probe(func,reference):
    """Outside timing, count actual dispatches and verify their exact inputs."""
    records = []
    def tap(symbols,graph):
        records.append(digest([symbols,graph]))
        return func(symbols,graph)
    inputs = []
    public = True
    with install(tap):
        for s in sources():
            ref = reference[_key(s)]
            inputs.extend(digest(x) for x in ref["pairs"])
            result = _invoke(lambda: _inspect(s,"flow",extra=s["tier"]=="guard"))
            public &= _same(result,ref["public"])
    return dict(binding=inputs==records,calls=len(records),public=public)


def _invoke(job):
    try:
        return job()
    except Exception as exc:
        # Never include paths or arbitrary messages in a published receipt.
        return {"raised":type(exc).__name__}



REFERENCE = "50ae5e8413bad689cf73b999e165ad0e420942c12eb4e05f42ccdcd60376687e"


def _expected(ref,channel):
    if channel=="public":
        return ref["public"]
    return [r["facts"]["flow"] for r in ref["public"][:len(ref["pairs"])]]


def _results(actual,wanted):
    equal = _same(actual,wanted)
    # The expectation is embedded once in a compressed offline reference.
    # Repeated equal outputs use its digest. No third-party error text is saved.
    row = dict(equal=equal, count=len(wanted))
    if not equal:
        row["positions"] = [i for i,w in enumerate(wanted) if not isinstance(actual,list)
                            or i>=len(actual) or not _same(actual[i],w)]
        row["extra"] = max(0,len(actual)-len(wanted)) if isinstance(actual,list) else 0
        try:
            row["observed"] = digest(actual)
        except (TypeError,ValueError,RecursionError):
            row["observed"] = None
        if isinstance(actual,list) and all(isinstance(r,dict) for r in actual):
            known = {"liveness size limit exceeded","liveness location limit exceeded",
                     "liveness iteration limit exceeded","local access outside modeled blocks",
                     "requires complete local bindings and control flow"}
            row["observedStatus"] = [
                ("complete" if r.get("complete") is True else "exception" if "raised" in r else
                 next((v for v in r.get("reasons",[]) if isinstance(v,str) and v in known),"other"))
                for r in actual if isinstance(r.get("reasons",[]),list)]
    return row


def _batch(s,func,channel,ref,*,timed):
    from jstring import Inspector
    if channel=="kernel":
        pairs = json.loads(encoded(ref["pairs"]))
        def job():
            return [func(a,b) for a,b in pairs]
    else:
        file,spans = s["file"],_sites(s,extra=s["tier"]=="guard")
        files = {file:s["source"]}
        def job():
            return Inspector(files).at_many(file,spans,facts="flow")
    if timed:
        start,cpu = perf_counter_ns(),process_time_ns()
        answers = _invoke(job)
        used,elapsed = process_time_ns()-cpu,perf_counter_ns()-start
    else:
        answers = _invoke(job)
    result = _results(answers,_expected(ref,channel))
    result.update(key=_key(s),channel=channel,
                  inputStable=channel=="public" or _same(pairs,ref["pairs"]))
    if timed:
        result.update(wallNs=elapsed,processNs=used)
    return result


def _stress(data,func):
    # Always pass new dictionaries. Hashes and independent search are outside
    # timing. A candidate cannot alter the next participant's input.
    for name,raw,answer in data:
        args = json.loads(raw)
        item = _results([_invoke(lambda:func(*args))],[answer])
        item.update(key=name, channel="direct", inputStable=_same(args,json.loads(raw)))
        yield item


def _workload():
    return {(_s["tier"],_s["language"]):_s for _s in sources()}


def _controls(work,func,ref,stress):
    controls = [_batch(work["guard",lang],func,channel,ref["guard/"+lang],timed=False)
                for channel in CHANNELS for lang in LANGUAGES]
    return controls+list(_stress(stress,func))


def _round(plan,work,func,ref,stress):
    output = []
    with install(func):
        for group in plan["tiers"]:
            for channel in plan["channels"]:
                gc.collect()
                for lang in plan["languages"]:
                    s = work[group,lang]
                    output.append(_batch(s,func,channel,ref[_key(s)],timed=True))
        protections = _controls(work,func,ref,stress)
    return dict(samples=output,controls=protections)


def _valid(records):
    return all(row["equal"] and row["inputStable"] for row in records)


def _measure(arms,ref,dest):
    work = _workload()
    stress = [(g["case"],encoded([g["symbols"],g["graph"]]),expected(g)) for g in graphs()]
    start = {name:_probe(f,ref) for name,f in arms.items()}
    _write(dest/"before.json",start)
    ledger = []
    for plan in schedule(tuple(arms)):
        for name in plan["arms"]:
            record = dict(round=plan["round"],arm=name,**_round(plan,work,arms[name],ref,stress))
            ledger.append(record)
            if plan["round"]==1:
                _write(dest/("first-"+name+".json"),record)
    _write(dest/"rounds.json.gz",ledger)
    end = {name:_probe(f,ref) for name,f in arms.items()}
    _write(dest/"after.json",end)
    return ledger,start,end


def _validate(records,arms,ref):
    work = _workload()
    direct = [row[0] for row in _metadata()["direct"]]
    order = [(plan,arm) for plan in schedule(arms) for arm in plan["arms"]]
    for (plan,name),data in zip(order,records,strict=True):
        require((plan["round"],name)==(data["round"],data["arm"]),"incorrect arm order")
        keys = [(k+"/"+l,c) for k in plan["tiers"] for c in plan["channels"] for l in plan["languages"]]
        controls = [("guard/"+l,c) for c in CHANNELS for l in LANGUAGES]+[(k,"direct") for k in direct]
        for group,expected_keys in (("samples",keys),("controls",controls)):
            for (key,channel),row in zip(expected_keys,data[group],strict=True):
                require(row["key"]==key and row["channel"]==channel,"sample order changed")
                size = 1 if channel=="direct" else len(_expected(ref[key],channel))
                require(row["count"]==size and type(row["equal"]) is bool and
                        type(row["inputStable"]) is bool, "semantic status missing")
                if group=="samples":
                    require(all(type(row[t]) is int and row[t]>0 for t in ("wallNs","processNs")),
                            "missing timing")
                    require(tuple(key.split("/")) in work, "unknown sample")
        require(sum(s["count"] for s in data["samples"]+data["controls"])==281,"count mismatch")


def _totals(records,arm,channel,group=None,language=None):
    selection = []
    for row in records:
        if row["arm"]==arm:
            values = [x for x in row["samples"] if x["channel"]==channel
                      and (group is None or x["key"].split("/")[0]==group)
                      and (language is None or x["key"].split("/")[1]==language)]
            require(values, "empty timing stratum")
            selection.append({k:sum(s[k] for s in values) for k in ("wallNs","processNs")})
    return selection


def _metrics(base,rows):
    result = {}
    for clock in ("wallNs","processNs"):
        ref = [z[clock] for z in base]
        sample = [z[clock] for z in rows]
        result[clock] = dict(time=stats(sample),
                             pairedSpeedup=stats([x/y for x,y in zip(ref,sample,strict=True)]),
                             pairedSavings=stats([x-y for x,y in zip(ref,sample,strict=True)]),
                             faster=sum(x>y for x,y in zip(ref,sample,strict=True)))
    return result


def _category(sample):
    if sample["channel"]!="direct":
        return "public-guard" if sample["key"].startswith("guard/") else "timed"
    name = sample["key"]
    if name=="outside":
        return "unowned-event"
    if name.startswith("incomplete") or name=="diagnostics":
        return "supplied-incomplete"
    if name.startswith(("blocks-","declarations-","ownership-budget-","iteration-budget-")):
        return "budget"
    return "small-graph"


def analyse(records,before,after,arms,ref):
    _validate(records,arms,ref)
    summaries = {}
    for name in arms:
        selected = [t for t in records if t["arm"]==name]
        items = [x for t in selected for x in t["samples"]+t["controls"]]
        problems = [dict(round=d["round"],key=s["key"],channel=s["channel"],
                         different=not s["equal"],mutation=not s["inputStable"])
                    for d in selected for s in d["samples"]+d["controls"] if not _valid([s])]
        good = dict(binding=True,calls=126,public=True)
        valid = _valid(items) and _same(before[name],good) and _same(after[name],good)
        by = {}
        for channel in CHANNELS:
            subsets = {}
            for group in (None,*TIERS):
                for language in (None,*LANGUAGES):
                    key = (group or "all")+"/"+(language or "all")
                    old = _totals(records,"original",channel,group,language)
                    trial = _totals(records,name,channel,group,language)
                    if valid:
                        subsets[key] = _metrics(old,trial)
            by[channel] = subsets
        classes = sorted({_category(s) for s in items})
        counts = {c:dict(checks=sum(s["count"] for s in items if _category(s)==c),
                         failedBatches=sum(not _valid([s]) for s in items if _category(s)==c))
                  for c in classes}
        summaries[name] = dict(equivalent=valid, checks=sum(x["count"] for x in items), categories=counts,
                               failedBatches=problems, times=by)
    if not summaries["original"]["equivalent"]:
        for result in summaries.values():
            result.update(equivalent=False, times={})
    return dict(schema=SCHEMA, rounds=ROUNDS, arms=summaries, ledger=digest(records))



def _driver():
    parent = Path(__file__).parent
    return {p:_hash_file(parent/p) for p in ("live_fixtures.py","live_truth.py","live_compare.py")}


def _load(name,path):
    # Only trusted benchmark adapters explicitly supplied by the experimenter.
    # No module is ever derived from, or selected by, the analyzed sources.
    name = "_study_liveness_"+name
    spec = util.spec_from_file_location(name,Path(path).resolve())
    require(spec is not None and spec.loader is not None,"expected explicit module")
    module = util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.modules[name]
    require(callable(getattr(module,"liveness",None)), "missing adapter entry")
    return module.liveness


def _seal_reference(ref):
    require(digest(ref)==REFERENCE,"reference differs")
    for s in sources():
        unit = ref[_key(s)]
        for site,(bindings,graph),row,shape in zip(s["ranges"], unit["pairs"],
                                                _expected(unit,"kernel"),unit["shape"],strict=True):
            require(_same(_slots(s,site["scene"],bindings,graph),shape), "graph inventory changed")
            answer = (truth(bindings,graph) if s["tier"]!="guard"
                      else rejection(bindings,graph,INCOMPLETE))
            require(_same(row,answer),"offline reachability mismatch")


def _brief(report):
    keys = ["all/all",*[x+"/all" for x in TIERS]]
    return {name:dict(equivalent=data["equivalent"],checks=data["checks"],
                      failures=len(data["failedBatches"]),
                      milliseconds={channel:{k:[round(batch[k]["wallNs"]["time"][p]/1e6,5)
                                                 for p in ("median","p95")] for k in keys if k in batch}
                                    for channel,batch in data["times"].items()})
            for name,data in report["arms"].items()}


def verify(fixed,folder):
    fixed,folder = Path(fixed),Path(folder)
    registration,package = _check(fixed)
    receipt = _read(folder/"receipt.json")
    require(receipt["protocol"]==registration and receipt["engine"]==package and receipt["driver"]==_driver(),
            "frozen package mismatch")
    require(receipt["files"]=={p.name:_hash_file(p) for p in sorted(folder.glob("*.json*"))
                               if p.name!="receipt.json"},"changed record")
    ref = _read(folder/"reference.json.gz")
    _seal_reference(ref)
    records = _read(folder/"rounds.json.gz")
    arms = tuple(receipt["arms"])
    for k,name in enumerate(arms):
        require(_same(records[k],_read(folder/("first-"+name+".json"))),"changed first pass")
    before,after = [_read(folder/(key+".json")) for key in ("before","after")]
    report = analyse(records,before,after,arms,ref)
    require(_same(report,_read(folder/"summary.json")), "score replay mismatch")
    return dict(receipt=digest(receipt), ledger=digest(records), results=_brief(report))


def measure(fixed,folder,*,original=None,python=None,rust=None,native=None,rust_source=None):
    from jstring.liveness import liveness
    fixed,dest = Path(fixed),Path(folder)
    registration,package = _check(fixed,loaded=True)
    require(gc.isenabled(),"enable normal GC before measuring")
    env = environment()
    require(env["hashSeedZero"] and env["singleCore"] is not False,
            "set PYTHONHASHSEED=0 and use one CPU")
    dest.mkdir()
    adapters = dict(original=liveness)
    prior,paths = None,{}
    if original is None:
        require(all(x is None for x in (python,rust,native,rust_source)), "register baseline separately")
        ref = build_reference()
    else:
        require(all(x is not None for x in (python,rust,native)), "both candidate arms are required")
        prior = verify(fixed,original)
        require(list(prior["results"])==["original"] and prior["results"]["original"]["equivalent"],
                "unverified baseline")
        ref = _read(Path(original)/"reference.json.gz")
        paths = dict(python=python, rust=rust, native=native)
        if rust_source is not None:
            paths["rustSource"] = rust_source
    require(digest(ref)==REFERENCE,"unstable reference data")
    _write(dest/"reference.json.gz",ref)
    artifacts = {k:_hash_file(v) for k,v in paths.items()}
    if prior is not None:
        adapters.update(python=_load("python",python),rust=_load("rust",rust))
        require(environment()==env and gc.isenabled(),"module changed benchmark process")
    raw,before,after = _measure(adapters,ref,dest)
    require(engine()==package and environment()==env and gc.isenabled(),"measurement environment changed")
    require(artifacts=={k:_hash_file(v) for k,v in paths.items()},"adapter changed")
    require(digest(ref)==REFERENCE,"input mutation")
    report = analyse(raw,before,after,tuple(adapters),ref)
    _write(dest/"summary.json",report)
    receipt = dict(schema=SCHEMA, protocol=registration, engine=package, driver=_driver(),
                   environment=env, arms=list(adapters), artifacts=artifacts,
                   baseline=prior["receipt"] if prior else None,
                   files={p.name:_hash_file(p) for p in sorted(dest.glob("*.json*"))})
    _write(dest/"receipt.json",receipt)
    return dict(receipt=digest(receipt), ledger=digest(raw), results=_brief(report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="job",required=True)
    for op in ("register","reference","paired","verify"):
        job = commands.add_parser(op)
        job.add_argument("fixed",type=Path)
        if op!="register":
            job.add_argument("folder",type=Path)
        if op=="paired":
            for flag in ("original","python","rust","native","rust-source"):
                job.add_argument("--"+flag,type=Path,required=flag!="rust-source")
    args = vars(parser.parse_args())
    job = args.pop("job")
    result = {"register":register,"reference":measure,"paired":measure,"verify":verify}[job](**args)
    print(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True))


if __name__=="__main__":
    main()

