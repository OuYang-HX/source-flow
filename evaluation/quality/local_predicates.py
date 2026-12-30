"""Offline study of Java local expression bounds through one public query.

All Java text is data. Python generates a small immutable inventory and grades
normal-path value sets independently of the analyzer. See local_predicates.md.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns, process_time_ns

from .local_predicate_cases import DOMAINS, SAFE, compact, digest, encode, freeze, points, require
from .local_predicate_audit import audit


FACT = "inferred_constraints"
SCHEMA = "local-predicates-v1"
HIT = {"exact-set", "exact-interval"}
SAFE_SUPPORT = HIT | {"tight-hull", "wide", "extra-values"}
COVER = HIT | {"tight-hull"}
Q_HASH = "ca5369b99621fbb62a5d0f0ad01198718334125dbe55cdd58c20e0c74dff9b8b"
Y_HASH = "d858ed567c69805fee57e56f69f3312717e6f70eea6c4ad7ef01cdc3e8a63177"
AUDIT_HASH = "118afa5a8e56cef5d44495f0723e76d2dd5e528cd22206d5aa96729d609119b2"


def _counts(xs):
    return dict(sorted(Counter(xs).items()))


def _commit(q, y):
    checked = audit()
    require(len(q) == len(y) == checked["count"] == 342, "denominator mismatch")
    require((digest(q),digest(y),checked["projection"]) == (Q_HASH,Y_HASH,AUDIT_HASH), "fixture drift")
    return dict(schema=SCHEMA, fact=FACT, questions=Q_HASH, labels=Y_HASH, audit=checked,
                distinctSources=len({i["source"] for i in q}), families=len({i["family"] for i in y}),
                mode=_counts(i["mode"] for i in y), track=_counts(i["track"] for i in y),
                storage=_counts(i["storage"] for i in y), transport=sum(i["transport"] for i in y))


def manifest():
    return _commit(*freeze())


def _write(path, value):
    with Path(path).open("xb") as handle:
        handle.write(encode(value))


def _read(path):
    data = Path(path).read_bytes()
    value = json.loads(data)
    require(encode(value) == data, "noncanonical record")
    return value


def register(folder):
    """Write a fresh seal. Reuse is an error, including partial registration."""
    q,y = freeze()
    seal = _commit(q,y)
    where = Path(folder)
    where.mkdir()
    for key, value in (("questions", q), ("labels", y), ("manifest", seal)):
        _write(where / (key+".json"), value)
    return seal


def _check_lock(where):
    where = Path(where)
    q, y = (_read(where / (key+".json")) for key in ("questions", "labels"))
    seal = _commit(q,y)
    require(seal == _read(where/"manifest.json"), "manifest mismatch")
    return q,y


def _contains(runs, truth):
    """Linear containment of sorted disjoint integer runs."""
    i = 0
    for left, right in truth:
        while i < len(runs) and runs[i][1] < left:
            i += 1
        if i == len(runs) or runs[i][0] > left or runs[i][1] < right:
            return False
    return True


def _position(q, row, exact=False):
    if not isinstance(row,dict) or row.get("file") != q["file"]:
        return False
    p = row.get("byteOffset")
    if not isinstance(p,dict) or type(row.get("line")) is not int:
        return False
    start, end = p.get("start"), p.get("end")
    b = q["source"].encode()
    if type(start) is not int or type(end) is not int or not (0 <= start < end <= len(b)):
        return False
    if row["line"] != 1+b[:start].count(b"\n"):
        return False
    try:
        b[:start].decode()
        text = b[start:end].decode()
    except UnicodeError:
        return False
    if exact:
        return p == q["site"]["byteOffset"] and row["line"] == q["site"]["line"]
    return bool(text.strip()) and not text.lstrip().startswith("//")


def _evidence(q, reply, fact):
    problems, roles = [], []
    if not _position(q,reply,exact=True) or reply.get("language") != "java":
        problems.append("target")
    records = fact.get("evidence")
    if not isinstance(records,list):
        return problems+["inventory"], roles
    if not records and fact.get("complete") is True:
        problems.append("missing")
    for e in records:
        if not _position(q,e):
            problems.append("location")
        if not isinstance(e,dict) or not isinstance(e.get("role"),str) or not e["role"].strip():
            problems.append("role")
        else:
            roles.append(e["role"])
    return sorted(set(problems)), roles


def _constraints(fact, storage, problems):
    """Return the conjunction, and independent component results for diagnostics."""
    bounds, values, unsafe = None, None, False
    lo, hi = DOMAINS[storage]
    interval = fact.get("interval")
    if interval is not None:
        if not isinstance(interval,dict) or not {"lower","upper"} <= interval.keys():
            problems.append("interval-shape")
        else:
            left, right = interval["lower"],interval["upper"]
            if left is None and right is None:
                problems.append("unbounded")
            elif (left is None or right is None) and fact.get("storageType") != storage:
                problems.append("unconfirmed-endpoint")
            elif not all(x is None or type(x) is int for x in (left,right)):
                problems.append("non-integer")
            else:
                unsafe |= any(x is not None and abs(x) > SAFE for x in (left,right))
                left, right = lo if left is None else left, hi if right is None else right
                if not lo <= left <= right <= hi:
                    problems.append("out-of-domain")
                if left <= right:
                    bounds = [[left,right]]
    raw = fact.get("values")
    if raw is not None:
        if not isinstance(raw,list) or not raw or any(type(x) is not int for x in raw):
            problems.append("value-shape")
        else:
            values = points(*raw)
            unsafe |= any(abs(x)>SAFE for x in raw)
            if len(set(raw)) != len(raw):
                problems.append("duplicate-value")
            if any(not lo <= x <= hi for x in raw):
                problems.append("out-of-domain")
    if values and bounds and not _contains(bounds,values):
        problems.append("inconsistent-pair")
    runs = values or bounds
    if values and bounds:
        a,b = bounds[0]
        runs = compact((max(a,l),min(b,r)) for l,r in values if r >= a and l <= b)
    return runs, bounds, values, unsafe


def _metric(mode, truth, runs, finite):
    if mode == "empty":
        return "vacuous"
    if not _contains(runs,truth):
        return "excluded"
    if mode == "full":
        return "full-claim"
    if runs == truth:
        return "exact-set" if finite else "exact-interval"
    if len(runs) and runs[0][0] == truth[0][0] and runs[-1][1] == truth[-1][1]:
        return "extra-values" if finite else "tight-hull"
    return "wide"


def judge(q, y, reply):
    """One row per frozen selection. Numeric accuracy and support are separate."""
    require(q["id"] == y["id"], "selection changed")
    base = {k:y[k] for k in ("id","family","storage","inputType","mode","track","transport")}
    if not isinstance(reply,dict):
        reply = {}
    facts = reply.get("facts")
    fact = facts.get(FACT) if isinstance(facts,dict) else None
    problems = []
    if not isinstance(fact,dict):
        problems.append("no-fact")
        fact = {}
    issues, roles = _evidence(q,reply,fact)
    complete, basis, reasons = fact.get("complete"),fact.get("basis"),fact.get("reasons")
    if type(complete) is not bool:
        problems.append("no-completeness")
    if not isinstance(reasons,list) or not all(isinstance(x,str) and x for x in reasons):
        problems.append("reason-shape")
    if basis not in ("finite","narrower","type-only","unknown"):
        problems.append("basis")
    if complete is True and fact.get("kind","integer") != "integer":
        problems.append("kind")
    runs, bounds, finite, unsafe = _constraints(fact,y["storage"],problems)
    truth, mode = y["runs"], y["mode"]
    metric = "malformed"
    if complete is True:
        if fact.get("storageType") != y["storage"]:
            problems.append("storage")
        if basis not in ("finite","narrower") or reasons:
            problems.append("completion-metadata")
        if runs is None:
            problems.append("no-values")
        else:
            metric = _metric(mode,truth,runs,finite is not None)
    elif complete is False:
        if not reasons:
            problems.append("missing-reason")
        if runs is not None:
            problems.append("incomplete-values")
        if basis not in ("unknown","type-only"):
            problems.append("incomplete-basis")
        metric = "protected" if mode in ("empty","full") else "unknown"
    valid = not problems and not issues
    return dict(**base, metric=metric, valid=valid, problems=sorted(set(problems)),
                evidenceProblems=issues, roles=roles, complete=complete, basis=basis,
                rawBeyondSafe=unsafe, storageObserved=fact.get("storageType"),
                partitionCount=fact.get("partitionCount"), partitionFallback=fact.get("partitionFallback"),
                unresolvedCall=fact.get("unresolvedCall"), intersection=runs,
                intervalExcludes=bounds is not None and not _contains(bounds,truth),
                valuesExclude=finite is not None and not _contains(finite,truth),
                strictSuccess=valid and metric in HIT | {"protected"},
                tightSupported=valid and metric in COVER,
                extremaTight=valid and metric in COVER | {"extra-values"},
                soundSupport=valid and metric in SAFE_SUPPORT)



def tally(rows):
    return dict(total=len(rows), metrics=_counts(r["metric"] for r in rows),
                complete=sum(r["complete"] is True for r in rows),
                strictSuccess=sum(r["strictSuccess"] for r in rows),
                tightSupported=sum(r["tightSupported"] for r in rows),
                extremaTight=sum(r["extremaTight"] for r in rows),
                soundSupport=sum(r["soundSupport"] for r in rows),
                strictProtected=sum(r["valid"] and r["metric"]=="protected" for r in rows),
                intervalExcludes=sum(r["intervalExcludes"] for r in rows),
                valuesExclude=sum(r["valuesExclude"] for r in rows),
                rawBeyondSafe=sum(r["rawBeyondSafe"] for r in rows),
                fallback=sum(r["partitionFallback"] is True for r in rows),
                invalid=sum(not r["valid"] for r in rows),
                problems=_counts(p for r in rows for p in r["problems"]),
                evidenceProblems=_counts(p for r in rows for p in r["evidenceProblems"]),
                roles=_counts(p for r in rows for p in r["roles"]))


def grade(q, y, replies):
    rows = []
    for a,b,r in zip(q,y,replies,strict=True):
        require(r["id"] == a["id"], "response order drift")
        rows.append(judge(a,b,r["reply"]))
    split = {}
    for key in ("mode","track","inputType","storage","transport","family"):
        split[key] = {str(v):tally([r for r in rows if r[key]==v]) for v in sorted({r[key] for r in rows})}
    return dict(summary=tally(rows), by=split, rows=rows)


def _clock():
    return perf_counter_ns(),process_time_ns()


def _elapsed(t0):
    end = _clock()
    return dict(wallNs=end[0]-t0[0],processNs=end[1]-t0[1])


def _pass(questions, inspector, reverse=False):
    """An inspector is local to one text and one traversal, never shared across arms."""
    previous, view = None, None
    records, times = [],[]
    order = reversed(questions) if reverse else iter(questions)
    t0 = _clock()
    for item in order:
        file, source = item["file"],item["source"]
        key = (file,source)
        fresh = key != previous
        ts = _clock()
        try:
            if fresh:
                view = inspector({file:source})
                previous = key
            pos = item["site"]["byteOffset"]
            reply = view.at(file,pos["start"],pos["end"],facts=FACT)
            # Snapshot before a subsequent call can mutate a shared result.
            reply = json.loads(encode(reply))
        except Exception as exc:
            # Messages could contain local paths. A raised exception earns no credit.
            reply = {"error":type(exc).__name__}
        times.append(dict(id=item["id"],fresh=fresh,**_elapsed(ts)))
        records.append(dict(id=item["id"],reply=reply))
    return records,dict(total=_elapsed(t0),queries=times)


def observe(questions, *, reverse=False):
    from jstring import Inspector
    return _pass(questions,Inspector,reverse)


def _project(q, y, first, backwards):
    canonical = backwards[::-1]
    original = grade(q,y,first)
    other = grade(q,y,canonical)
    mismatch = [a["id"] for a,b in zip(first,canonical,strict=True) if encode(a)!=encode(b)]
    changes = [a["id"] for a,b in zip(original["rows"],other["rows"],strict=True) if encode(a)!=encode(b)]
    return dict(schema=SCHEMA, manifest=digest(_commit(q,y)), first=digest(first),
                reverse=digest(backwards), report=original, reverseSummary=other["summary"],
                changedAnswers=mismatch, changedScores=changes)


def run():
    """Deterministic in-process replay with this environment's public Inspector."""
    q,y = freeze()
    _commit(q,y)
    first = observe(q)[0]
    reverse = observe(q,reverse=True)[0]
    return dict(first=first, reverse=reverse, scores=_project(q,y,first,reverse))


def _engine():
    # This supplementary fingerprint covers the source package without importing
    # any scorer or candidate-internal functions.
    import jstring
    root = Path(jstring.__file__).parent
    files = {p.relative_to(root).as_posix():sha256(p.read_bytes()).hexdigest()
             for p in sorted(root.rglob("*.py")) if p.is_file()}
    require("inspection.py" in files, "missing inspector module")
    return dict(modules=len(files), sourceDigest=digest(files))


def measure(fixed,output):
    q,y = _check_lock(fixed)
    dest = Path(output)
    dest.mkdir()
    version = _engine()
    _write(dest/"engine.json",version)
    first, elapsed = observe(q)
    _write(dest/"first.json",first)
    _write(dest/"first-times.json",elapsed)
    reverse, back = observe(q,reverse=True)
    _write(dest/"reverse.json",reverse)
    _write(dest/"reverse-times.json",back)
    require(version == _engine(), "engine changed during measurement")
    scores = _project(q,y,first,reverse)
    _write(dest/"scores.json",scores)
    return verify(fixed,dest)


def verify(fixed,output):
    q,y = _check_lock(fixed)
    dest = Path(output)
    a,b = (_read(dest/(name+".json")) for name in ("first","reverse"))
    recomputed = _project(q,y,a,b)
    require(encode(_read(dest/"scores.json")) == encode(recomputed), "score mismatch")
    durations = {}
    for tag,records in (("first",a),("reverse",b)):
        timing = _read(dest/(tag+"-times.json"))
        require([i["id"] for i in records] == [i["id"] for i in timing["queries"]], "time order")
        require(sum(t["fresh"] for t in timing["queries"]) == len({i["source"] for i in q}),"view count")
        for name in ("wallNs","processNs"):
            require(timing["total"][name] >= sum(t[name] for t in timing["queries"]) >= 0, "bad times")
        durations[tag] = timing["total"]
    return dict(engine=_read(dest/"engine.json"), first=digest(a), reverse=digest(b),
                scores=digest(recomputed), durations=durations,
                summary=recomputed["report"]["summary"],reverseSummary=recomputed["reverseSummary"],
                changedAnswers=len(recomputed["changedAnswers"]),changedScores=len(recomputed["changedScores"]))


def compare(fixed, baseline, candidate):
    arms = [verify(fixed,folder) for folder in (baseline,candidate)]
    prior,current = [_read(Path(folder)/"scores.json")["report"]["rows"] for folder in (baseline,candidate)]
    pairs = list(zip(prior,current,strict=True))
    require(all(a["id"]==b["id"] for a,b in pairs), "different measurements")
    checks = dict(strict=lambda x:x["strictSuccess"], tight=lambda x:x["tightSupported"],
                  extrema=lambda x:x["extremaTight"], sound=lambda x:x["soundSupport"], valid=lambda x:x["valid"],
                  excluded=lambda x:x["metric"]=="excluded",
                  emptyClaim=lambda x:x["metric"]=="vacuous",
                  malformed=lambda x:bool(x["problems"]), badEvidence=lambda x:bool(x["evidenceProblems"]))
    changes = {k:dict(gained=[b["id"] for a,b in pairs if not test(a) and test(b)],
                      lost=[a["id"] for a,b in pairs if test(a) and not test(b)])
               for k,test in checks.items()}
    moves = _counts(a["metric"]+" -> "+b["metric"] for a,b in pairs)
    return dict(arms=arms, transitions=moves, changes=changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    jobs = parser.add_subparsers(dest="operation",required=True)
    for name in ("freeze","run","verify","compare"):
        p = jobs.add_parser(name)
        p.add_argument("fixed",type=Path)
        if name != "freeze":
            p.add_argument("output",type=Path)
        if name == "compare":
            p.add_argument("candidate",type=Path)
    args = parser.parse_args()
    if args.operation == "freeze":
        result = register(args.fixed)
    elif args.operation == "run":
        result = measure(args.fixed,args.output)
    elif args.operation == "verify":
        result = verify(args.fixed,args.output)
    else:
        result = compare(args.fixed,args.output,args.candidate)
    print(encode(result).decode(),end="")


if __name__ == "__main__":
    main()

