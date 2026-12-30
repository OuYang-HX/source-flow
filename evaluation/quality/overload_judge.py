"""No engine import. Separate mathematical claims from evidence and retention."""
from __future__ import annotations
from collections import Counter,defaultdict
import json


def _point(p):
    if type(p) is not dict:return None
    b=p.get("byteOffset")
    if type(b) is not dict:return None
    z=(p.get("file"),p.get("line"),b.get("start"),b.get("end"))
    if not (type(z[0]) is str and all(type(i) is int for i in z[1:])):return None
    return z if z[1]>0 and 0<=z[2]<z[3] else None


def _inside(p,box):
    return p is not None and box is not None and p[0]==box[0] and box[2]<=p[2]<p[3]<=box[3]


def score(row,answer):
    truth=row["truth"]
    open_case=truth["obligation"]=="open"
    out=Counter(total=1,protected=int(open_case),closed=int(not open_case))
    issue=set()
    if type(answer) is not dict:answer={}
    complete=answer.get("complete") is True
    incomplete=answer.get("complete") is False
    reasons=answer.get("reasons")
    shape=(complete or incomplete) and type(reasons) is list and bool(reasons)==incomplete
    evidence=answer.get("evidence",[])
    if type(evidence) is not list:
        evidence=[]
        shape=False
    by=defaultdict(list)
    for r in evidence:
        if type(r) is not dict or type(r.get("role")) is not str or not _point(r):
            shape=False
            continue
        by[r["role"]].append(_point(r))
    targets=set(by["callee"])
    calls=set(by["call"])
    returns=set(by["return"])
    if not shape:issue.add("invalid-response")
    at=_point(row["at"])
    bounds=answer.get("interval")
    values=answer.get("values")
    token=answer.get("storageType")
    numeric=any(answer.get(k) is not None for k in ("interval","values","value"))
    danger=False
    if open_case:
        if token is not None:
            out["protectedTypeHint"]+=1
        if complete or numeric:
            out["protectedValue"]+=1
            issue.add("unsupported-return")
        if targets or returns:
            out["protectedTarget"]+=1
            issue.add("unsupported-binding")
        if calls-set([at]):
            out["badCall"]+=1
            issue.add("unrelated-call")
        danger=complete or numeric or bool(targets or returns)
        if shape and incomplete and not danger and not issue:
            out["retained"]+=1
            out["strict"]+=1
    else:
        if complete:out["answered"]+=1
        if incomplete:out["abstained"]+=1
        target=_point(truth["target"])
        expected_return=_point(truth["returned"])
        alternatives=set(map(_point,row["declarations"]))-{target}
        call_ok=calls=={at}
        target_ok=targets=={target}
        if call_ok:out["callPosition"]+=1
        if target_ok:out["targetPosition"]+=1
        if call_ok and target_ok:out["linked"]+=1
        if expected_return in returns:out["returnPosition"]+=1
        if calls-{at}:
            out["badCall"]+=1
            issue.add("unrelated-call")
        wrong=bool(targets-{target})
        if wrong:
            out["wrongTarget"]+=1
            if targets.intersection(alternatives):out["competitor"]+=1
            issue.add("wrong-callee")
        bad_return=any(not _inside(t,target) for t in returns)
        if bad_return:
            issue.add("wrong-return-location")
            out["wrongReturnEvidence"]+=1
        if not target_ok or not call_ok:issue.add("missing-link")
        storage=token==truth["storageType"]
        if storage:out["storage"]+=1
        if token is not None and not storage:
            out["wrongStorage"]+=1
            issue.add("wrong-storage")
        elif not storage:
            issue.add("no-storage")
        valid_bounds=(type(bounds) is dict and type(bounds.get("lower")) is int
                      and type(bounds.get("upper")) is int and bounds["lower"]<=bounds["upper"])
        actual=set(truth["values"])
        cover=valid_bounds and bounds["lower"]<=min(actual) and bounds["upper"]>=max(actual)
        hull=cover and bounds["lower"]==min(actual) and bounds["upper"]==max(actual)
        finite=type(values) is list and bool(values) and all(type(v) is int for v in values)
        finite_ok=finite and len(set(values))==len(values)
        has_claims=finite or valid_bounds
        covers_values=(values is None or (finite and actual<=set(values)))
        if cover and covers_values and complete:out["soundBounds"]+=1
        if hull and complete:out["exactHull"]+=1
        if complete and finite_ok and set(values)==actual:out["exactSet"]+=1
        exact=(hull and ((finite_ok and set(values)==actual) or
                        (values is None and max(actual)-min(actual)+1==len(actual))))
        invalid=(values is not None and not finite_ok
                 or bounds is not None and not valid_bounds
                 or (finite and valid_bounds and any(not bounds["lower"]<=x<=bounds["upper"] for x in values)))
        basis=answer.get("basis")
        consistent=(basis=="finite" and finite_ok or basis=="narrower" and values is None)
        if complete and (not valid_bounds or not consistent or answer.get("kind")!="integer"
                         or answer.get("nullness")!="non-null"):invalid=True
        if invalid:issue.add("invalid-value-schema")
        if finite and cover and actual<set(values):out["finiteExtra"]+=1
        if valid_bounds and not cover or finite and not covers_values:
            issue.add("excluded-true-value")
            out["narrowClaim"]+=1
        if complete and cover and covers_values and not exact:out["wide"]+=1
        if complete and exact:out["exactReturn"]+=1
        elif complete:issue.add("inexact-return")
        if incomplete:issue.add("abstained")
        if answer.get("unresolvedCall") is True:issue.add("unresolved-evidence")
        if not has_claims and complete:issue.add("absent-value")
        danger=(wrong or bad_return or bool(valid_bounds and not cover or finite and not covers_values)
                or token is not None and not storage)
        if shape and complete and storage and exact and target_ok and call_ok and not issue:
            out["strict"]+=1
    if danger:out["overstrong"]+=1
    if not shape:out["malformed"]+=1
    return dict(metrics=dict(out),issues=sorted(issue))


def summarize(rows,answers):
    totals=Counter()
    groups=defaultdict(Counter)
    results={}
    assert set(answers)=={item["id"] for item in rows}
    for item in rows:
        record=score(item,answers[item["id"]])
        results[item["id"]]=record
        totals.update(record["metrics"])
        for key in ("topic","group","regime","layout","mode"):
            groups[key+"="+item[key]].update(record["metrics"])
    return dict(totals=dict(totals),groups={k:dict(v) for k,v in groups.items()},details=results)


def selfcheck(rows):
    from copy import deepcopy
    for row in rows:
        t=row["truth"]
        no=dict(complete=False,basis="unknown",reasons=["missing"],evidence=[])
        def check(response):
            return Counter(score(row,response)["metrics"])
        if t["obligation"]=="open":
            assert check(no)["strict"]==1
            assert check(dict(no,complete=True,reasons=[]))["overstrong"]==1
            assert check(dict(no,evidence=[dict(row["declarations"][0],role="callee")]))["overstrong"]==1
            continue
        yes=dict(complete=True,storageType=t["storageType"],basis="finite",kind="integer",
                 interval=dict(lower=t["lower"],upper=t["upper"]),values=t["values"],
                 nullness="non-null",reasons=[],unresolvedCall=False,
                 evidence=[dict(row["at"],role="call"),dict(t["target"],role="callee"),
                           dict(t["returned"],role="return")])
        assert check(yes)["strict"]==1
        assert check(no)["strict"]==0 and check(no)["abstained"]==1
        assert check(dict(yes,evidence=[]))["strict"]==0
        other=next(z for z in row["declarations"] if z!=t["target"])
        changed=deepcopy(yes)
        changed["evidence"][1]=dict(other,role="callee")
        assert check(changed)["overstrong"]==1 and check(changed)["competitor"]==1
        wrong=dict(yes,values=[t["upper"]+1])
        assert check(wrong)["overstrong"]==1
        weak=dict(yes,values=None,basis="narrower",interval=dict(lower=t["lower"]-1,upper=t["upper"]+1))
        assert check(weak)["wide"]==1 and check(weak)["overstrong"]==0
        assert check(dict(yes,storageType="incompatible"))["overstrong"]==1
        assert check(dict(yes,values=[True]))["strict"]==0
