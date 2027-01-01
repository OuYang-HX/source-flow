"""Reuse all original view hits, checking role and source spans independently."""
from collections import Counter
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, marker_roles_study as roles, view_frames_study as frames,
               view_obligations_study as sets)
from .marker_roles_study import OLD, NEW, _run, _span, _wire
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"view_roles"
BASES = {"paths":frames, "sets":sets}


def register():
    return dict(script=digest(Path(__file__)), runner=digest(Path(roles.__file__)),
                sources={k:digest(v.ROOT/"checks.json") for k,v in BASES.items()})


def inputs():
    for group,base in BASES.items():
        rows = base.tasks()
        x = read(base.ROOT/"checks.json")
        _check(x["registration"]==(base.register(rows) if base is frames else base.register()),
               "changed source tasks")
        packet = branch_probe.load(base.ROOT/"replies.json.gz",x["raw"])
        for file,(key,src,_) in base.calls.population(rows).items():
            c,raw = rows[key],src.encode()
            marks = [dict(file=c["file"],ruleId=rule,text=raw[a:b].decode(),
                          range=dict(byteOffset=dict(start=a,end=b))) for rule,a,b in packet["hits"][file]]
            yield group,group+"/"+key,c,raw,marks,packet["answers"][key]["report"]["items"][0]["after"]


def score(packets):
    seen,counts = set(),{k:Counter() for k in BASES}
    for group,key,c,raw,marks,original in inputs():
        seen.add(key)
        total,opts = counts[group],c["options"]
        old,new = packets[key][OLD],packets[key][NEW]
        before,first = _wire(old,OLD,marks)
        after,last = _wire(new,NEW,marks)
        target = (c["start"],c["end"])
        _check(before[target]==after[target]==original and last<=first and
               (target in first)==(target in last)==(c["expected"]!="absent"),"changed original observation")
        total.update(pages=1,raw=len(marks),prior=len(first),selected=len(last),
                     oldBytes=old["size"],newBytes=new["size"])
        stop = "release" if opts["check"].startswith("release-") else "use"
        for site in after:
            if site in first-last:
                f = after[site]["facts"][c["fact"]]
                proof = f["marker"]
                role = proof["role"]
                a,b = site
                d,e = _span(proof["declaration"])
                _check(f["comparison"]=="support" and f["check"]==opts["check"]
                       and role in {"use","release","acquire","derive","otherAcquire","refresh","clear",
                                    "withdraw","mark"} and role!=stop and _span(proof["call"])==site
                       and raw[a:b].partition(b"(")[0]==opts[role].encode()
                       and opts[role].encode()+b"(" in raw[d:e] and 0<=d<e<=len(raw), "unconfirmed role")
                total["role_"+role] += 1
            else:
                _check(before[site]==after[site],"unclassified answer changed")
        _check(new["queue"]["supporting"]==len(first-last),"changed support count")
    _check(packets.keys()==seen and counts["paths"]["raw"]==3380 and counts["sets"]["raw"]==1470,
           "changed denominators")
    return counts


def capture(folder):
    packets,times = {},Counter()
    for i,(_,key,c,data,marks,_) in enumerate(inputs()):
        order = (OLD,NEW) if i%2 else (NEW,OLD)
        packets[key] = {q:_run(c,data,marks,q,times) for q in order}
    counts = score(packets)
    folder.mkdir(parents=True,exist_ok=False)
    atlas._save(folder/"checks.json",dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz",packets), counts=counts))


def observations(folder=ROOT):
    x = read(folder/"checks.json")
    _check(register()==x["registration"],"different measurement code or inputs")
    result = score(branch_probe.load(folder/"replies.json.gz", x["raw"]))
    _check(x["counts"]==result,"different counts")
    return result


if __name__=="__main__":
    print(observations())
