"""Closed-world scoring against a frozen construction ledger, without engine imports."""
from collections import Counter,defaultdict
from .endpoint_builder import pack,digest,weight,RAILS
from pathlib import Path
import json,sys

def multiset(items):return Counter(pack(a) for a in items)


def relations(paths):
    return [s for p in paths for s in p["steps"] if s["kind"]=="parameter-argument"]


def score(truth,fact,old=None):
    s=Counter(queries=1)
    status=truth["status"]
    caps=truth["caps"]
    obs=fact.get("paths",[])
    paths=truth["allPaths"]
    prefix=paths[:truth["prefix"]]
    actual=multiset(obs)
    allowed=multiset(paths)
    needed=multiset(prefix)
    rels=multiset(relations(obs))
    valid=multiset(relations(paths))
    required=multiset(relations(prefix))
    s["reportedPaths"]=len(obs)
    s["reportedEdgeOccurrences"]=rels.total()
    s["wrongEdges"]=len(rels.keys()-valid.keys())
    s["wrongEdgeOccurrences"]=(rels-valid).total()
    s["inventedPaths"]=(actual-allowed).total()
    s["knownPaths"]=(actual&allowed).total()
    s["reportedUnknownTerminals"]=sum(p["terminal"]["kind"]=="unknown" for p in obs)
    s["incompletePaths"]=sum(not p["complete"] for p in obs)
    s["reportedComplete"]=int(fact["complete"])
    s["truncated"]=int(fact["truncated"])
    s["unknown"]=int(not fact["truncated"] and not fact["complete"])
    s["functionCut"]=int(RAILS["functions"] in fact["reasons"])
    s["siteCost"]=sum(weight(p) for p in obs)
    s["overCap"]=int(s["siteCost"]>caps["sites"] or len(obs)>caps["paths"] or
                     any(len(relations([p]))>caps["depth"] or len(p["steps"])>48 for p in obs))
    base=(fact["kind"]=="argument-sources" and fact["scope"]=="snapshot-resolved-positional"
          and type(fact["complete"]) is bool and type(fact["truncated"]) is bool
          and bool(fact.get("limitations")) and bool(fact.get("reasons"))!=fact["complete"]
          and not s["inventedPaths"] and not s["overCap"])
    known_unresolved=truth["unresolved"]
    if status=="observe":
        s["boundaryOnly"]=1
        ok=bool(base and ((actual==allowed and fact["complete"] and not fact["truncated"])
                          or (actual==multiset(paths[:-1]) and fact["truncated"]
                              and not fact["complete"] and fact["reasons"]==[RAILS["functions"]])))
        s["boundaryConsistent" if ok else "boundaryDiscrepancy"]=1
    else:
        s["scored"]=1
        s["requiredPaths"]=needed.total()
        s["coveredPaths"]=(actual&needed).total()
        s["missingPaths"]=(needed-actual).total()
        s["beyondPrefix"]=(actual-needed).total()
        s["requiredEdgeOccurrences"]=required.total()
        s["missingEdgeOccurrences"]=(required-rels).total()
        s["additionalEdgeOccurrences"]=(rels-required).total()
        s["wrongComplete"]=int(fact["complete"] and (status!="full" or actual!=needed))
        s["requiredCut"]=int(status=="cut")
        s["lostCut"]=int(status=="cut" and not fact["truncated"])
        s["unexpectedCut"]=int(status!="cut" and fact["truncated"])
        s["unresolvedExact"]=int(known_unresolved==fact["unresolvedSites"])
        reasons={r for p in prefix for r in p["reasons"]}|set(truth["cuts"])
        if known_unresolved: reasons.add("unresolved calls in snapshot language group")
        # Limited before obtaining the index may leave unresolvedSites unobserved.
        early=not prefix and status=="cut"
        indexing=(fact["indexUsed"] is True and fact["unresolvedSites"]==known_unresolved) or (
            early and fact["indexUsed"] is False and fact["unresolvedSites"] is None)
        ok=bool(base and indexing and actual==needed and fact["complete"] is (status=="full")
                and fact["truncated"] is (status=="cut") and fact["reasons"]==sorted(reasons))
        s["exact" if ok else "discrepancy"]=1
    if old is not None:
        hard=old["truncated"] and RAILS["functions"] not in old["reasons"]
        s["priorHard"]=int(hard)
        s["lostPriorHard"]=int(hard and not fact["truncated"])
        s["priorComplete"]=int(old["complete"])
        s["completeChanged"]=int(old["complete"] and old!=fact)
        s["uncutChanged"]=int(not old["truncated"] and old!=fact)
        s["priorCutResolved"]=int(old["truncated"] and not fact["truncated"] and status!="observe" and ok)
        s["lostValidPaths"]=((multiset(old["paths"])&allowed)-actual).total()
        s["newValidPaths"]=((actual&allowed)-multiset(old["paths"])).total()
        s["oldHardResponseChanged"]=int(hard and old!=fact)
    return s,ok


def evaluate(ledger,rows,old=None):
    overall=Counter()
    by=defaultdict(Counter)
    details={}
    assert set(ledger["labels"])==set(rows)
    if old: assert set(old)==set(rows)
    for q in ledger["queries"]:
        ident=q["id"]
        label=ledger["labels"][ident]
        row=rows[ident]
        s,ok=score(label,row["fact"],old[ident]["fact"] if old else None)
        s["unstable"]=int(not row["stable"])
        s["tooManySlices"]=int(row["resources"]["data_slice"]>label["caps"]["functions"])
        details[ident]=dict(ok=bool(ok and row["stable"] and not s["tooManySlices"]),metrics=dict(s))
        overall.update(s)
        for key in (q["lang"],label["family"],"state-"+label["status"],"typed" if q["limits"] or q.get("indexLimits") else "public"):
            by[key].update(s)
    return dict(inventory=ledger["inventory"],summary=dict(overall),by=dict(by),details=details)


def load(path):return json.loads(Path(path).read_bytes())


def save(path,value):
    with Path(path).open("xb") as f:f.write(pack(value))


if __name__=="__main__":
    ledger=load(sys.argv[1])
    root=Path(sys.argv[2])
    a,b=load(root/"forward.json"),load(root/"reverse.json")
    previous=load(Path(sys.argv[3])/"forward.json") if len(sys.argv)>3 else None
    report=evaluate(ledger,a,previous)
    unstable=[k for k in a if a[k]["fact"]!=b[k]["fact"] or not b[k]["stable"]]
    report["reverseChanged"]=unstable
    report["responseDigest"]=digest({k:v["fact"] for k,v in a.items()})
    save(root/"score.json",report)
    print(json.dumps({"metrics":report["summary"],"reverse":len(unstable),
                      "responseDigest":report["responseDigest"]},sort_keys=True))
