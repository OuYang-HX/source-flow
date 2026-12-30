"""Check earlier reports in full. Expose every changed site and recompute its original score."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from . import (bounds_oracle as bounds, equivalent, numeric, overload_trial as overload,
               partitions, replay_compare, restriction_oracle as restriction, uses_trial)
from .replay import _check, _json


def _load(root, name):
    return json.loads((root/(name+".json")).read_bytes())


def _compare(rows, raw, group):
    left,right = rows
    _check(left.keys()==right.keys(),"different question set")
    details,added,removed = {},Counter(),Counter()
    for name in sorted(left):
        if left[name]==right[name]:
            continue
        a,b = (raw(index[name]) for index in rows)
        old,new = (record.pop("evidence") for record in (a,b))
        _check(left[name]==right[name],"non-evidence difference in "+name)
        details[name] = dict(before=old,after=new)
        added.update(x["role"] for x in new if x not in old)
        removed.update(x["role"] for x in old if x not in new)
    return dict(group=group,questions=len(left),changed=len(details),added=added,removed=removed,details=details)


def _verify_normalized(old,new,roots,name,engines):
    if old[name]==new[name]:
        return None
    a,b = [replay_compare._normalize(root,name,e) for root,e in zip(roots,engines,strict=True)]
    if name=="uses-trial-score.json":
        for (packet,_),root in zip([a,b],roots,strict=True):
            _check(packet.pop("answers")==uses_trial.digest(_load(root,"uses-trial")),
                   "different use response identity")
    _check(a==b,"unexpected change "+name)
    return dict(fields=a[1],before=old[name])


def _partition(roots,engines):
    for name,questions,ref in partitions.groups(partitions.registration()):
        key = "adapted-"+name
        rows = []
        for root,engine in zip(roots,engines,strict=True):
            data = _load(root,key)
            _check(numeric.prior_score(questions,ref,data,engine)==_load(root,key+"-score"),
                   "different adapted score "+name)
            rows.append({r["id"]:r for r in data})
        yield _compare(rows,lambda row:row["first"]["facts"]["inferred_constraints"],key)


def _bound(roots,engines,group):
    responses = []
    if group=="bounds-blind":
        questions = bounds.inventory("blind")
        grade = lambda a:bounds.score(questions,a)
    else:
        q,y = restriction.freeze(group)
        original = _load(Path(__file__).parent/"results"/"relations"/"reference",group)
        grade = lambda a:restriction._score(q,y,a,original)
    for root,engine in zip(roots,engines,strict=True):
        data = _load(root,group)
        score = _load(root,group+"-score")
        _check(data["engine"]==engine and grade(data)==score and score["responses"]==data["digest"],
               "changed projection scoring "+group)
        responses.append(data)
    def header(r):
        return {k:v for k,v in r.items() if k not in {"engine","digest","answers"}}
    _check(header(responses[0])==header(responses[1]),"changed projection registration")
    scores = [_load(root,group+"-score") for root in roots]
    for score in scores:
        score.pop("engine")
        score.pop("responses")
    _check(scores[0]==scores[1],"different constraint grade "+group)
    return _compare([x["answers"] for x in responses],
                    lambda r:r["response"]["facts"]["inferred_constraints"],group)


def _overload(roots):
    rows = overload._panel()[0]
    arms = [_load(root,"overloads") for root in roots]
    _check(all(arm==overload._report(rows,arm["answers"]) for arm in arms),"different overload grade")
    changes,_ = overload._paired(rows,*arms)
    report = _compare([arm["answers"] for arm in arms],lambda item:item,"overloads")
    report.update(transitions=changes)
    return report


def compare(before,after):
    """Directories up through partitions, then numeric, relations, positions, paths."""
    _check(len(before)==len(after)==15,"expected complete previous evidence")
    report = replay_compare.compare(before[:-4],after[:-4])
    engines = report["before"],report["after"]
    report["sites"] = {}
    for name,a,b in zip(("numeric","relations","positions","paths"),before[-4:],after[-4:],strict=True):
        roots = a,b
        (start,old),(end,new) = [equivalent._read(r) for r in roots]
        _check((start,end)==engines and old.keys()==new.keys(), "inconsistent prior inventory")
        special,normalized = set(),{}
        if name=="numeric":
            records = [*_partition(roots,engines),_bound(roots,engines,"bounds-blind")]
        elif name=="relations":
            records = [_bound(roots,engines,k) for k in ("dev","sealed")]
        elif name=="positions":
            records = [_overload(roots)]
        else:
            records = []
        for row in records:
            group = row["group"]
            report["sites"][group] = row
            special.add(group+".json")
            if group in {"bounds-blind","dev","sealed"}:
                special.add(group+"-score.json")
        for f in sorted(old):
            if f in special:
                normalized[f] = dict(checked="site evidence and regraded",before=old[f])
            elif info:=_verify_normalized(old,new,roots,f,engines):
                normalized[f] = info
        report["files"] += len(new)
        report["evidence"][name] = new
        report["normalized"][name] = normalized
    return report
