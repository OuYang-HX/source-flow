"""Receiver sanity checks. Only measure() uses the public source inspector."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from .receiver_sanity_cases import cases, encode


MANIFEST = "81b0c8266e9328f8a3c1920a07627b4d44b78621a23ee9fa4cfb2b8e31465824"
LOW, HIGH = -(2**31), 2**31-1


def check(condition, why):
    if not condition:
        raise ValueError(why)


def digest(value):
    return sha256(encode(value)).hexdigest()


def panel():
    rows = cases()
    check(digest(rows) == MANIFEST, "changed input or label")
    return rows


def engine_digest(root):
    acc = sha256()
    for file in sorted(root.rglob("*.py"), key=lambda f: f.relative_to(root).as_posix()):
        name = file.relative_to(root).as_posix()
        checksum = sha256(file.read_text(encoding="utf-8").encode()).hexdigest()
        acc.update(encode([name,checksum])+b"\n")
    return acc.hexdigest()


def _position(loc):
    if type(loc) is not dict:
        return b"?"
    return encode([loc.get("file"), loc.get("line"), loc.get("byteOffset")])


def _fit(observed, wanted, declared=None):
    if not observed:
        return "absent"
    if observed == wanted:
        return "exact"
    if declared and observed == {declared}:
        return "declaration"
    if not wanted:
        return "present"
    if wanted <= observed:
        return "extra"
    if observed & wanted:
        return "partial"
    return "other"


def evidence(q, answer, fact):
    data = fact.get("evidence")
    valid = type(data) is list and all(type(row) is dict for row in data)

    def found(role):
        return {_position(r) for r in data if r.get("role") == role} if valid else set()

    methods = {_position(t["method"]) for t in q["targets"]}
    returns = {_position(t["result"]) for t in q["targets"]}
    declaration = _position(q["declaration"]) if q["declaration"] else None
    position = _position(q["selection"])
    return dict(location=_position(answer) == position, shape=valid, call=position in found("call"),
                receiver=_position(q["receiver"]) in found("receiver"),
                method=_fit(found("callee"), methods, declaration),
                result=_fit(found("return"), returns), intType=fact.get("storageType") == "int")


def value_status(q, fact):
    if fact["complete"] is False:
        return "residual" if any(fact.get(k) is not None for k in ("interval", "values")) else "unresolved"
    bounds, entries = fact.get("interval"), fact.get("values")
    if bounds is None and entries is None:
        return "missing"
    if bounds is not None:
        if type(bounds) is not dict or not {"lower", "upper"} <= bounds.keys():
            return "bad-range"
        low, high = bounds["lower"], bounds["upper"]
        low, high = LOW if low is None else low, HIGH if high is None else high
        if type(low) is not int or type(high) is not int or low > high:
            return "bad-range"
        low, high = max(LOW,low), min(HIGH,high)
    else:
        low, high = LOW, HIGH
    if entries is not None and (type(entries) is not list or not all(type(v) is int for v in entries)):
        return "bad-values"
    # All expression types with an oracle are int. Treat an interval and a listed
    # set as simultaneous constraints. A one-point interval needs no second witness.
    allowed = None if entries is None else {v for v in entries if low <= v <= high}
    if q["policy"] == "invalid":
        return "invalid-assertion"
    if low == LOW and high == HIGH and allowed is None:
        return "type-only"
    if q["policy"] == "incomplete":
        return "unsupported-assertion"
    if q["policy"] == "open":
        return "excluded-open"
    expected = set(q["values"])
    if any(not (low <= v <= high) or (allowed is not None and v not in allowed) for v in expected):
        return "excluded"
    size = high-low+1 if allowed is None else len(allowed)
    return "exact" if size == len(expected) else "wider"


def grade(q, reply):
    if type(reply) is not dict or "error" in reply:
        return dict(status="error")
    facts = reply.get("facts")
    fact = facts.get("inferred_constraints") if type(facts) is dict else None
    if type(fact) is not dict or type(fact.get("complete")) is not bool:
        return dict(status="no-fact")
    ev = evidence(q, reply, fact)
    status = value_status(q, fact)
    why = fact.get("reasons")
    metadata = type(why) is list and bool(why) != fact["complete"] and ev["location"] and ev["shape"]
    matched = (status == "exact" and metadata and ev["call"] and ev["result"] == "exact"
               and ev["method"] == "exact")
    return dict(status=status, metadata=metadata, evidence=ev, withRuntimePositions=matched)


def score(rows, answers):
    totals, policies, families, details = Counter(), {}, {}, {}
    for scene in rows:
        group = families.setdefault(scene["family"], Counter())
        for q in scene["queries"]:
            key = q["id"]
            grade_row = grade(q, answers.get(key))
            details[key] = dict(**grade_row, policy=q["policy"], family=scene["family"])
            status = grade_row["status"]
            keys = ["queries", status]
            if grade_row.get("withRuntimePositions"):
                keys.append("withRuntimePositions")
            if grade_row.get("metadata") is False:
                keys.append("metadata-error")
            if status in {"exact", "wider", "excluded"}:
                ev = grade_row["evidence"]
                keys += ["method-"+ev["method"], "result-"+ev["result"]]
                keys += [key for key in ("location","receiver","call","intType") if ev[key]]
            for table in (totals, group, policies.setdefault(q["policy"], Counter())):
                table.update(keys)
    return dict(totals=totals, policies=policies, families=families, details=details)


def times(seq):
    data = sorted(seq)
    n = len(data)
    return dict(n=n, total=sum(data), p50=data[(n-1)//2], p95=data[(95*n-1)//100]) if n else dict(n=0)


def time_summary(ns):
    return dict(first=times(v["query"] + v["setup"] for v in ns.values() if v["setup"] is not None),
                later=times(v["query"] for v in ns.values() if v["setup"] is None),
                repeat=times(v["repeat"] for v in ns.values()))


def measure(engine, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    check(engine_digest(root) == engine, "engine mismatch")
    rows = panel()
    ns, answers, changes = {}, {}, {}
    for scene in rows[::-1] if reverse else rows:
        files = list(scene["files"].items())
        order = scene["queries"][::-1] if reverse else scene["queries"]
        begin = perf_counter_ns()
        try:
            inspector = jstring.Inspector(dict(files[::-1] if reverse else files))
        except Exception as exc:
            for q in order:
                answers[q["id"]] = dict(error=type(exc).__name__)
            continue
        setup = perf_counter_ns() - begin

        def ask(query):
            place = query["selection"]
            span = place["byteOffset"]
            try:
                return inspector.at(place["file"], span["start"], span["end"], facts="inferred_constraints")
            except Exception as exc:
                return dict(error=type(exc).__name__)

        original = {}
        for i, q in enumerate(order):
            key = q["id"]
            begin = perf_counter_ns()
            actual = ask(q)
            ns[key] = dict(setup=setup if not i else None, query=perf_counter_ns()-begin)
            original[key] = actual
            answers[key] = json.loads(encode(actual))
        for q in order[::-1]:
            key = q["id"]
            begin = perf_counter_ns()
            repeat = ask(q)
            ns[key]["repeat"] = perf_counter_ns()-begin
            if encode(repeat) != encode(answers[key]):
                changes.setdefault(key, {})["repeat"] = repeat
        for key, item in original.items():
            if encode(item) != encode(answers[key]):
                changes.setdefault(key, {})["mutated"] = item
    check(digest(rows) == MANIFEST and engine_digest(root) == engine, "collector changed")
    return dict(manifest=MANIFEST, engine=engine, reverse=reverse, answers=answers,
                answerDigest=digest(answers), changes=changes, scores=score(rows, answers),
                ns=ns, summaryNs=time_summary(ns))


def rescore(path):
    raw = Path(path).read_bytes()
    data = json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
    check(data["manifest"] == MANIFEST and digest(data["answers"]) == data["answerDigest"],"different inputs")
    check(encode(score(panel(), data["answers"])) == encode(data["scores"]), "different scores")
    check(time_summary(data["ns"]) == data["summaryNs"], "different timing")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--reverse",action="store_true")
    parser.add_argument("--rescore",type=Path)
    args = parser.parse_args()
    if args.rescore:
        data = rescore(args.rescore)
    elif args.engine and args.out:
        data = measure(args.engine, args.reverse)
        with args.out.open("xb") as file:
            file.write(encode(data))
    elif not (args.engine or args.out or args.reverse):
        rows = panel()
        print(MANIFEST, len(rows), Counter(q["policy"] for s in rows for q in s["queries"]))
        return
    else:
        parser.error("provide both --engine and --out")
    print(json.dumps(dict(engine=data["engine"], reverse=data["reverse"], digest=data["answerDigest"],
                          totals=data["scores"]["totals"], changes=len(data["changes"]), ns=data["summaryNs"]),
                     sort_keys=True))


if __name__ == "__main__":
    main()
