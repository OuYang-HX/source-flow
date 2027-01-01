"""Use all 7,780 archived call sites of the seven drawing inventory questions."""
from collections import Counter
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, branch_inventory_study, call_observations as calls,
               disposition_study, handle_study, marker_roles_study as roles)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"inventory_roles"
STUDIES = dict(identity=handle_study, disposition=disposition_study, branches=branch_inventory_study)
SIZES = dict(identity=1310, disposition=2950, branches=3520)
RELEASE = ("wrong-family", "uncleared-release", "double-release")


def register():
    return dict(script=digest(Path(__file__)), base=digest(Path(roles.__file__)),
                sources={name:digest(m.ROOT/"checks.json") for name,m in STUDIES.items()})


def inputs():
    for group, study in STUDIES.items():
        rows = study.tasks()
        checks = read(study.ROOT/"checks.json")
        registration = study.register(rows) if group == "branches" else study.register()
        _check(checks["registration"] == registration, "different preregistration")
        packet = branch_probe.load(study.ROOT/"replies.json.gz",checks["raw"])
        for file,(key,src,_) in calls.population(rows).items():
            c = rows[key]
            data = src.encode()
            marks = [dict(file=c["file"], ruleId=rule, text=data[a:b].decode(),
                          range=dict(byteOffset=dict(start=a,end=b))) for rule,a,b in packet["hits"][file]]
            yield group,group+"/"+key,c,data,marks


def score(packets):
    counts = {g:Counter() for g in STUDIES}
    seen = set()
    for group,key,c,data,marks in inputs():
        seen.add(key)
        count = counts[group]
        old, new = (packets[key][q] for q in (roles.OLD, roles.NEW))
        before, first = roles._wire(old, roles.OLD, marks)
        after, last = roles._wire(new, roles.NEW, marks)
        target = c["start"],c["end"]
        _check(before[target] == after[target] and
               after[target]["facts"][c["fact"]]["comparison"] == c["expected"] and
               (target in first) == (target in last) == (c["expected"] != "absent"), "labelled drift")
        count.update(pages=1, total=len(marks), old=len(first), selected=len(last),
                     oldBytes=old["size"], newBytes=new["size"],
                     oldSent=old["size"] if first else 0, newSent=new["size"] if last else 0)
        count["label_"+c["expected"]] += 1
        roles_here = 0
        forbidden = {"release","otherRelease"} if c["model"] in RELEASE else {"use"}
        for site,side in after.items():
            if site == target:
                continue
            f = side["facts"][c["fact"]]
            if f.get("comparison") != "support":
                _check((site in first)==(site in last), "unexplained removal")
                if site in last:
                    count["unlabelledKept"] += 1
                else:
                    count["unlabelledAnswered"] += 1
                continue
            proof = f["marker"]
            role = proof["role"]
            a,b = site
            d,e = roles._span(proof["declaration"])
            name = c["options"][role].encode()
            _check(role in ("acquire","otherAcquire","use","release","clear") and role not in forbidden
                   and site in first and site not in last and roles._span(proof["call"]) == site
                   and data[a:b].split(b"(",1)[0] == name and name+b"(" in data[d:e]
                   and 0 <= d < e <= len(data) and (e<=a or b<=d), "unexpected non-observation")
            roles_here += 1
            count["support_"+role] += 1
        _check(new["queue"]["supporting"] == roles_here == len(first)-len(last),
               "missing role detail")
        count["supporting"] += roles_here
    _check(seen == packets.keys() and {k:v["total"] for k,v in counts.items()}==SIZES, "different inputs")
    return counts


def capture(folder):
    packets,times = {},Counter()
    for i,(_,key,c,data,marks) in enumerate(inputs()):
        order = (roles.OLD,roles.NEW) if i%2 else (roles.NEW,roles.OLD)
        packets[key] = {q:roles._run(c,data,marks,q,times) for q in order}
    counts = score(packets)
    folder.mkdir(parents=True,exist_ok=False)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(), counts=counts,
                 raw=branch_probe.save(folder/"replies.json.gz",packets), timesNs=times))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(register()==checks["registration"],"changed scoring")
    result = score(branch_probe.load(folder/"replies.json.gz",checks["raw"]))
    _check(checks["counts"]==result,"different routing")
    return result


if __name__=="__main__":
    print(observations())
