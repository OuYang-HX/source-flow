"""Evaluate the exact Java expression selected for return evidence. No sample execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from time import perf_counter_ns


FACT = "inferred_constraints"
MANIFEST = "8ab1ca067abd118cc24646a91149f980eab6a01a56fa5238215c78d3a0c6f802"
BASELINE = "b93c403522713bf1df3c4416c27c50ba79807edf4ca8316bc7d29eefe8c98e90"
ROLES = ("call", "callee", "return")


def encode(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(x):
    return sha256(encode(x)).hexdigest()


def engine_digest(directory):
    result = sha256()
    for file in sorted(directory.rglob("*.py"), key=lambda p:p.relative_to(directory).as_posix()):
        name = file.relative_to(directory).as_posix()
        content = sha256(file.read_text(encoding="utf-8").encode()).hexdigest()
        result.update(json.dumps([name, content], separators=(",", ":")).encode()+b"\n")
    return result.hexdigest()


def manifest(source=None):
    file = Path(source) if source else Path(__file__).with_suffix(".json")
    data = file.read_bytes()
    if sha256(data).hexdigest() != MANIFEST:
        raise ValueError("return evidence label or file changed")
    rows = json.loads(data)
    if digest(rows) != MANIFEST:
        raise ValueError("noncanonical list")
    return rows


def _point(location):
    if type(location) is not dict or type(location.get("byteOffset")) is not dict:
        return None
    span = location["byteOffset"]
    point = location.get("file"), location.get("line"), span.get("start"), span.get("end")
    if (type(point[0]) is str and all(type(x) is int for x in point[1:])
            and point[1] > 0 and 0 <= point[2] < point[3]):
        return point
    return None


def _inside(candidate, owner):
    return candidate[0] == owner[0] and owner[2] <= candidate[2] < candidate[3] <= owner[3]


def _sets(question):
    return {k: {(p["role"], _point(p)) for p in v} for k, v in question["locations"].items()}


def _values(trace, expected):
    """Numerical accuracy, independently of evidence. Never enumerate a reported interval."""
    full = trace.get("complete") is True
    interval, values = trace.get("interval"), trace.get("values")
    any_data = interval is not None or values is not None or trace.get("value") is not None
    if not full:
        return "residual" if any_data else "unknown"
    if not expected:
        return "false-confirmation"
    if type(interval) is not dict or "lower" not in interval or "upper" not in interval:
        return "bad-range"
    a,b = interval["lower"], interval["upper"]
    if (any(v is not None and type(v) is not int for v in (a,b))
            or (a is not None and b is not None and a > b)):
        return "bad-range"
    if ((a is not None and a > expected[0]) or (b is not None and b < expected[-1])):
        return "omitted"
    tight = (a,b) == (expected[0],expected[-1])
    if trace.get("basis") == "finite":
        if (type(values) is not list or not values or any(type(x) is not int for x in values)
                or len(values) != len(set(values))):
            return "bad-finite"
        if not set(expected) <= set(values):
            return "omitted"
        if (a is not None and min(values) < a) or (b is not None and max(values) > b):
            return "inconsistent"
        return "exact" if tight and sorted(values)==expected else "wider"
    if trace.get("basis") == "narrower" and values is None:
        return "exact" if tight and b-a+1 == len(expected) else "wider"
    return "bad-basis"


def grade(question, answer, known_return_sites):
    flags, counts = set(), Counter()
    aligned = _point(answer) == _point(question["selection"])
    facts = answer.get("facts") if type(answer) is dict else None
    trace = facts.get(FACT) if type(facts) is dict else None
    if not aligned:
        flags.add("unaligned")
    if type(trace) is not dict:
        trace = {}
        flags.add("no-fact")
    complete, reasons = trace.get("complete"), trace.get("reasons")
    if (type(complete) is not bool or type(reasons) is not list or any(type(s) is not str or not s for s in reasons)
            or bool(reasons) == complete):
        flags.add("malformed")
    raw = trace.get("evidence", [])
    if type(raw) is not list:
        flags.add("bad-evidence")
        raw = []
    seen = set()
    for item in raw:
        p = _point(item)
        if not p or type(item.get("role")) is not str:
            flags.add("bad-evidence")
            continue
        role = item["role"]
        if role in ROLES and aligned:
            if (role,p) in seen:
                counts["repeated-positions"] += 1
            seen.add((role,p))
    parts = _sets(question)
    permitted = set().union(*parts.values())
    mandatory = parts["primary"] | parts["inner"]
    excess = seen - permitted
    owners = [p for role,p in permitted if role == "callee"]
    if excess:
        for role,p in excess:
            counts["extra-"+role] += 1
            if role == "return" and any(_inside(p,owner) for owner in owners):
                flags.add("additional-return" if p in known_return_sites else "wrong-return-offset")
            else:
                flags.add("outside-"+role)
    for group, entries in parts.items():
        for role, p in entries:
            name = group+"-"+role
            counts[name+"-expected" if group in ("primary","inner") else name+"-available"] += 1
            counts[name+"-hit"] += int((role,p) in seen)
    for role,p in mandatory - seen:
        flags.add("missing-"+("primary" if (role,p) in parts["primary"] else "inner")+"-"+role)
    expected_type = question["storageType"]
    current_type = trace.get("storageType")
    boundary = bool(question["boundary"])
    if current_type is not None:
        if expected_type is not None and current_type != expected_type:
            flags.add("wrong-type")
        elif boundary:
            counts["type-hint"] += 1
    status = _values(trace, question["values"])
    counts["queries"] = 1
    if boundary:
        counts["protected"] = 1
        if status != "unknown":
            flags.add(status)
        if not flags and complete is False:
            counts["withheld"] = 1
    else:
        counts["answerable"] = 1
        counts["value-"+status] = 1
        if status != "exact":
            flags.add(status)
        if current_type is None:
            flags.add("missing-type")
        if trace.get("unresolvedCall") is True:
            flags.add("unresolved-call")
        if complete and trace.get("kind") != "integer":
            flags.add("wrong-kind")
        for role in ROLES:
            required = {p for r,p in mandatory if r == role}
            supplied = {p for r,p in seen if r == role}
            allowed = {p for r,p in permitted if r == role}
            if required <= supplied <= allowed:
                counts["exact-"+role] = 1
        if not flags:
            counts["strict"] = 1
            if parts["decision"] <= seen:
                counts["with-decisions"] = 1
                if parts["eager"] <= seen:
                    counts["all-evaluated"] = 1
    unsafe = {"wrong-type", "omitted", "inconsistent", "false-confirmation", "residual",
              "outside-callee", "outside-return", "wrong-return-offset"}
    if flags & unsafe:
        counts["overclaim"] = 1
    return dict(metrics=dict(counts), issues=sorted(flags), numeric=status,
                missing=sorted(mandatory-seen), extra=sorted(excess))


def score(rows, answers):
    totals, details = Counter(), {}
    for scene in rows:
        all_returns = {_point(p) for q in scene["queries"] for pts in q["locations"].values()
                       for p in pts if p["role"] == "return"}
        for q in scene["queries"]:
            answer = answers.get(q["id"])
            outcome = grade(q,answer,all_returns)
            totals.update(outcome["metrics"])
            totals.update("issue-"+m for m in outcome["issues"])
            details[q["id"]] = dict(family=scene["family"], **outcome)
    return dict(totals=dict(totals), details=details)


def _timing(samples):
    values = sorted(samples)
    n = len(values)
    return (dict(n=n, total=sum(values), p50=values[(n-1)//2], p95=values[ceil(.95*n)-1])
            if n else dict(n=0))


def evaluate(rows, expected_engine, reverse=False):
    import jstring
    path = Path(jstring.__file__).parent
    if engine_digest(path) != expected_engine or digest(rows) != MANIFEST:
        raise ValueError("unregistered engine or panel")
    answers, mutations, clocks = {}, {}, {}
    def query(view, point):
        try:
            return view.at(point["file"], **point["byteOffset"], facts=FACT)
        except Exception as exc:
            return {"exception": type(exc).__name__}
    for scene in (reversed(rows) if reverse else rows):
        ordered = list(reversed(scene["queries"])) if reverse else scene["queries"]
        start = perf_counter_ns()
        try:
            view = jstring.Inspector(scene["sources"])
        except Exception as exc:
            for q in ordered:
                answers[q["id"]] = {"constructionError": type(exc).__name__}
            continue
        setup = perf_counter_ns()-start
        original = {}
        for i,q in enumerate(ordered):
            key = q["id"]
            start = perf_counter_ns()
            answer = query(view,q["selection"])
            elapsed = perf_counter_ns()-start
            answers[key] = json.loads(encode(answer))
            original[key] = answer
            start = perf_counter_ns()
            second = query(view,q["selection"])
            warm = perf_counter_ns()-start
            if encode(second) != encode(answers[key]):
                mutations.setdefault(key,{})["repeated"] = second
            clocks[key] = dict(firstNs=elapsed+(setup if not i else 0),repeatNs=warm,newView=not i)
        for q in reversed(ordered):
            key = q["id"]
            last = query(view,q["selection"])
            if encode(last) != encode(answers[key]):
                mutations.setdefault(key,{})["afterSiblings"] = last
            if encode(original[key]) != encode(answers[key]):
                mutations.setdefault(key,{})["mutated"] = original[key]
    if engine_digest(path) != expected_engine or digest(rows) != MANIFEST:
        raise ValueError("inputs or engine changed")
    scored = score(rows,answers)
    return dict(engine=expected_engine, manifest=MANIFEST, reverse=reverse, answers=answers,
                answerDigest=digest(answers), score=scored, mutations=mutations, ns=clocks,
                initial=_timing(t["firstNs"] for t in clocks.values() if t["newView"]),
                sibling=_timing(t["firstNs"] for t in clocks.values() if not t["newView"]),
                repeat=_timing(t["repeatNs"] for t in clocks.values()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path)
    p.add_argument("--engine", help="required exact SHA-256 for measurement")
    p.add_argument("--rescore", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--reverse", action="store_true")
    args = p.parse_args()
    rows = manifest(args.manifest)
    if args.rescore:
        raw = json.loads(args.rescore.read_bytes())
        if raw["manifest"] != MANIFEST or digest(raw["answers"]) != raw["answerDigest"]:
            raise ValueError("incorrect response digest")
        current = score(rows,raw["answers"])
        if digest(current) != digest(raw["score"]):
            raise ValueError("score drift")
        print(json.dumps(current["totals"],sort_keys=True))
    elif args.engine and args.out:
        result = evaluate(rows,args.engine,args.reverse)
        with args.out.open("xb") as f:
            f.write(encode(result))
        print(json.dumps(dict(answerDigest=result["answerDigest"],totals=result["score"]["totals"],
                              changed=len(result["mutations"]), initial=result["initial"],
                              sibling=result["sibling"],repeat=result["repeat"]),sort_keys=True))
    elif not args.engine and not args.out:
        print(MANIFEST, len(rows), sum(len(scene["queries"]) for scene in rows))
    else:
        p.error("both --out and --engine required for measurement")


if __name__ == "__main__":
    main()
