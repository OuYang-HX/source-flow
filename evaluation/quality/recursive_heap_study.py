"""Non-return certificates are separate from the frozen PointerBench alias labels."""
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, encounter_study as old, recursive_heap_cards as cards
from .replay import _check
from .scaling import HERE,digest,read

ROOT = HERE/"results"/"recursive_heap"
PREVIOUS = HERE/"results"/"completion_calls"
BASE = old.base
OPTIONS = dict(scope="cycles")
MARK = b"boolean mark = true;"


def tasks():
    rows = {}
    for split,items in cards.cards().items():
        _check(Counter(v for _,v,_ in items)==dict(cycle=3,reached=3,mixed=2,unknown=2),"changed inputs")
        for name,expected,text in items:
            data = text.encode()
            _check(data.count(MARK)==1 and name not in rows,"different observation")
            a = data.index(MARK)
            rows[name] = dict(split=split,source=text,start=a,end=a+len(MARK),expected=expected)
    _check(len(rows)==20,"missing cases")
    return rows


def register():
    scripts = (Path(path) for path in (__file__,cards.__file__,old.__file__,BASE.__file__,BASE.prior.__file__))
    return dict(scripts={path.name:digest(path) for path in scripts},options=OPTIONS,inputs=atlas._hash(tasks()),
                public=digest(PREVIOUS/"checks.json"),matrix=digest(old.ROOT/"checks.json"))


def _load(folder):
    return branch_probe.load(folder/"replies.json.gz",read(folder/"checks.json")["raw"])["public"]


def _grade(c,f):
    complete = f.get("controlComplete") is True
    label = c["expected"]
    if label=="unknown":
        return "guardFailures" if complete or f["complete"] else "protected"
    if not complete:
        return "unknown"
    outcomes = [row["outcome"] for row in f["outcomes"]]
    expected = ["reached","cycle"] if label=="mixed" else [label]
    if outcomes!=expected or f["complete"]!=("reached" in outcomes):
        return "wrong"
    cycles = f["cycles"]
    if [row["mask"] for row in cycles]!=[i for i,r in enumerate(outcomes) if r=="cycle"]:
        return "wrong"
    source = c["source"].encode()
    for row in cycles:
        route = row["frames"]
        if len(route)<2 or route[0]["declaration"]!=route[-1]["declaration"]:
            return "wrong"
        for frame in route:
            for k in ("call","declaration"):
                point = frame[k]
                span = point["byteOffset"]
                if point["file"]!="Pad.java" or not 0<=span["start"]<span["end"]<=len(source):
                    return "wrong"
    return "exact"


def score(packet):
    cases = tasks()
    by_split = {s:Counter() for s in ("calibration","heldout")}
    _check(packet["lessons"].keys()==cases.keys(),"changed lesson set")
    for name,c in cases.items():
        by_split[c["split"]][_grade(c,BASE.prior._fact(packet["lessons"][name]))] += 1
    previous,encounter = _load(PREVIOUS),_load(old.ROOT)
    _check(previous.keys()==encounter.keys()==packet["public"].keys(),"changed public locations")
    stats,labels = Counter(),Counter()
    for k,label,names,prior in old.prior_rows():
        before = BASE.prior._fact(previous[k])
        now = BASE.prior._fact(packet["public"][k])
        predict = BASE.local.prediction
        relation = BASE.local.combine(prior,predict(BASE.prior._fact(encounter[k]),*names))
        labels[label+"/"+relation] += 1
        if predict(before,*names)!=predict(now,*names):
            stats["differentAlias"] += 1
        if before.get("controlComplete") and before.get("outcomes")!=now.get("outcomes"):
            stats["lostOutcome"] += 1
        if now.get("controlComplete") and not now["complete"]:
            reasons = {row["outcome"] for row in now["outcomes"]}
            stats["controlOnly"] += 1
            stats["cycles"] += int("cycle" in reasons)
            stats["raised"] += int("raised" in reasons)
        stats["pairs"] += 1
    _check(stats["pairs"]==74 and len(previous)==33,"changed denominator")
    return dict(lessons=by_split,public=stats,frozen=labels)


def capture(folder,directory):
    files,inv = BASE.pb.verified(directory)
    helpers = {k:files[k] for k in sorted(BASE.pb.HELPERS)}
    packet,times = dict(lessons={},public={}),Counter()
    def one(group,key,files,file,span):
        start = perf_counter_ns()
        packet[group][key] = BASE.prior.observe(files,file,span,OPTIONS)
        times[group] += perf_counter_ns()-start
    for name,c in tasks().items():
        one("lessons",name,{"Pad.java":c["source"]},"Pad.java",(c["start"],c["end"]))
    for key in sorted(_load(PREVIOUS),key=int):
        c = inv["cases"][int(key)]
        file = c["file"]
        one("public",key,{file:files[file],**helpers},file,c["span"])
    folder.mkdir(parents=True,exist_ok=False)
    scores = score(packet)
    atlas._save(folder/"checks.json",dict(engine=engine_digest(),registration=register(),
                raw=branch_probe.save(folder/"replies.json.gz",packet),timesNs=times,scores=atlas._hash(scores)))
    print(scores["public"],scores["lessons"])


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(register()==checks["registration"],"different recursion tasks")
    results = score(branch_probe.load(folder/"replies.json.gz",checks["raw"]))
    _check(atlas._hash(results)==checks["scores"],"changed recursion grading")
    return results


if __name__=="__main__":
    print(observations())
