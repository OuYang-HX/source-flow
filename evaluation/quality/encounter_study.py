"""Observe Java references after traversing a small, locally populated collection."""
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, completion_heap_study as base, encounter_cards
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"encounter"
OPTIONS = dict(scope="iteration")


def tasks():
    result = {}
    for card in encounter_cards.cases():
        src = card["source"].encode()
        marker = b"boolean mark = true;"
        _check(src.count(marker)==1, "changed statement")
        first = src.index(marker)
        result[card["id"]] = dict(card,start=first,end=first+len(marker))
    _check(len(result)==26, "different lessons")
    return result


def register():
    paths = [Path(__file__),Path(encounter_cards.__file__),Path(base.__file__),Path(base.local.__file__)]
    return dict(scripts={p.name:digest(p) for p in paths},cards=atlas._hash(tasks()), contract=OPTIONS,
                prior=digest(base.ROOT/"checks.json"),sources=base.pb.INPUT_HASH,inventory=base.pb.INVENTORY_HASH)


def prior_rows():
    a,b = base.previous.baseline()
    cached = branch_probe.load(base.previous.ROOT/"replies.json.gz",base.PRIOR)
    members = branch_probe.load(base.base.ROOT/"replies.json.gz",base.MEMBERS)
    prior = branch_probe.load(base.ROOT/"replies.json.gz",read(base.ROOT/"checks.json")["raw"])
    _check(base.score(prior)["public"]["unknown"]==12, "different baseline")
    for row in a["prior"]["rows"]:
        k,label = str(row["case"]),row["expected"]
        meta = a["public"][k]
        names = meta["target"],meta["peers"][str(row["pair"])]
        old = row["reconciled"]
        for answer in (meta["answer"], *(p["public"][k] for p in (b,cached,members,prior))):
            old = base.local.combine(old,base.local.prediction(base.prior._fact(answer),*names))
        yield k,label,names,old


def _lesson(card, f):
    if card["expected"]=="unknown":
        return "guardFailures" if f["complete"] else "protected"
    if not f["complete"]:
        return "unknown"
    names = [x["name"] for x in f["variables"]]
    if names.count("left")!=1 or names.count("right")!=1:
        return "wrong"
    a,b = names.index("left"),names.index("right")
    pair = {f["variables"][i]["id"] for i in (a,b)}
    truth = {p["objects"][a]==p["objects"][b] for p in f["paths"]}
    relation = "may" if len(truth)==2 else "must" if True in truth else "distinct"
    matches = [r["relation"] for r in f["pairs"] if {r["left"],r["right"]}==pair]
    ok = (matches==[relation] and relation==card["expected"] and f["scope"]=="iteration"
          and all(p["visited"] and p["objects"][a] is not None and p["objects"][b] is not None for p in f["paths"]))
    return "exact" if ok else "wrong"


def score(packet):
    rows = tasks()
    _check(rows.keys()==packet["lessons"].keys(),"changed questions")
    groups = {k:Counter() for k in ("total","calibration","heldout")}
    for k,c in rows.items():
        status = _lesson(c,base.prior._fact(packet["lessons"][k]))
        groups["total"][status] += 1
        groups[c["split"]][status] += 1
    previous, current, combined = Counter(), Counter(), Counter()
    changes, seen = Counter(), set()
    for k,label,names,old in prior_rows():
        seen.add(k)
        f = base.prior._fact(packet["public"][k])
        new = base.local.prediction(f,*names)
        result = base.local.combine(old,new)
        for group, value in ((previous,old),(current,new),(combined,result)):
            group[label+"/"+value] += 1
        changes.update(inputs=1, gained=int(old=="unknown" and result==label),
                       lost=int(old==label and result!=label), conflicts=int({old,new}=={"alias","distinct"}),
                       wrong=int(result not in ("unknown",label)),unknown=int(result=="unknown"))
    _check(seen==packet["public"].keys() and len(seen)==33 and changes["inputs"]==74,"changed scope")
    return dict(lessons=groups,changes=changes,previous=previous,current=current,combined=combined)


def capture(folder,directory):
    files,inv = base.pb.verified(directory)
    support = {k:files[k] for k in sorted(base.pb.HELPERS)}
    packet,times = dict(public={},lessons={}),Counter()
    def run(group,k,sources,path,span):
        start = perf_counter_ns()
        packet[group][k] = base.prior.observe(sources,path,span,OPTIONS)
        times[group] += perf_counter_ns()-start
    for k,c in tasks().items():
        run("lessons",k,{"Pad.java":c["source"]},"Pad.java",(c["start"],c["end"]))
    for k in sorted({r[0] for r in prior_rows()},key=int):
        c = inv["cases"][int(k)]
        path = c["file"]
        run("public",k,{path:files[path],**support},path,c["span"])
    result = score(packet)
    folder.mkdir(parents=True,exist_ok=False)
    atlas._save(folder/"checks.json",dict(engine=engine_digest(), registration=register(),
                raw=branch_probe.save(folder/"replies.json.gz",packet), timesNs=times, scores=atlas._hash(result)))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(register()==checks["registration"], "changed questions")
    result = score(branch_probe.load(folder/"replies.json.gz",checks["raw"]))
    _check(checks["scores"]==atlas._hash(result),"changed grading")
    return result


if __name__=="__main__":
    print(observations())
