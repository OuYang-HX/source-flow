"""Run from the source root with the engine on PYTHONPATH."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from dispatch_groups_cases import cases

ROOT = Path(__file__).parent / "results" / "dispatch_groups"
LOW, HIGH = -2**31, 2**31 - 1
BASE = "af82a0b044ca30e13ac692dd08d5fe1df11fc93d1c38a33fe4d17a622bb8bca9"


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def save(path, obj):
    with path.open("xb") as stream:
        stream.write(encode(obj) + b"\n")


def position(item):
    if isinstance(item, dict):
        span = item.get("byteOffset")
        if isinstance(span, dict):
            return encode([item.get("file"), item.get("line"), span.get("start"), span.get("end")])
    return b"?"


def valid(q, item):
    name = item.get("file")
    span = item.get("byteOffset")
    if not isinstance(name, str) or name not in q["files"] or not isinstance(span, dict):
        return False
    data = q["files"][name].encode()
    a, b = span.get("start"), span.get("end")
    if not (type(a) is type(b) is int and 0 <= a < b <= len(data)):
        return False
    try:
        data[:a].decode()
        data[a:b].decode()
    except UnicodeError:
        return False
    return type(item.get("line")) is int and item["line"] == data[:a].count(b"\n") + 1


def classify(q, f):
    complete = f.get("complete")
    values, bounds = f.get("values"), f.get("interval")
    if type(complete) is not bool:
        return "missing"
    if not complete:
        return "unknown" if values is bounds is None else "residual"
    if values is bounds is None:
        return "missing"
    lo, hi = LOW, HIGH
    if bounds is not None:
        if not isinstance(bounds, dict) or not {"lower", "upper"} <= bounds.keys():
            return "malformed"
        a, b = bounds["lower"], bounds["upper"]
        if any(v is not None and type(v) is not int for v in (a, b)):
            return "malformed"
        lo, hi = max(lo, a if a is not None else LOW), min(hi, b if b is not None else HIGH)
        if lo > hi:
            return "malformed"
    if values is not None:
        if not isinstance(values, list) or any(type(v) is not int for v in values):
            return "malformed"
        values = {v for v in values if lo <= v <= hi}
    if values is None and (lo, hi) == (LOW, HIGH):
        return "type_only"
    if q["policy"] != "finite":
        return "assertion_ungraded" if q["policy"] == "limit" else "overclaim"
    truth = {w["value"] for w in q["witnesses"]}
    if any(v < lo or v > hi or (values is not None and v not in values) for v in truth):
        return "excluded"
    size = hi - lo + 1 if values is None else len(values)
    return "exact" if size == len(truth) else "wider"


def grade(q, response, key):
    reply = response if isinstance(response, dict) else {}
    facts = reply.get("facts")
    f = facts.get(key) if isinstance(facts, dict) else None
    f = f if isinstance(f, dict) else {}
    status = "error" if "error" in reply else classify(q, f)
    rows = f.get("evidence")
    shape = isinstance(rows, list) and all(isinstance(r, dict) and isinstance(r.get("role"), str)
                                           for r in rows)
    if not shape:
        rows = []

    def found(role):
        return {position(r) for r in rows if r["role"] == role}

    reasons = f.get("reasons")
    checks = dict(location=position(reply) == position(q["selection"]),
                  validCoordinates=all(valid(q, r) for r in rows), evidenceShape=shape,
                  reasons=isinstance(reasons, list) and bool(reasons) != f.get("complete"),
                  call=position(q["selection"]) in found("call"),
                  receiver=position(q["receiver"]) in found("receiver"),
                  intType=f.get("storageType") == "int")
    result = dict(status=status, **checks)
    result["missingFields"] = not (shape and isinstance(reasons, list)
                                    and type(f.get("complete")) is bool and "storageType" in f
                                    and position(reply) != b"?" and status != "missing")
    if q["policy"] == "finite":
        for role, label in [("callee", "callee"), ("return", "result")]:
            expected = {position(w[label]) for w in q["witnesses"]}
            observed = found(role)
            result["missing_" + role] = len(expected - observed)
            result["extra_" + role] = len(observed - expected)
        result["joint"] = (status == "exact" and all(checks.values())
                           and not any(result[k] for k in ("missing_callee", "missing_return",
                                                            "extra_callee", "extra_return")))
    return result


def collect(panel, inspector, key, reverse):
    calls = []
    for q in panel[::-1] if reverse else panel:
        files = sorted(q["files"].items(), reverse=reverse)
        selection = q["selection"]
        span = selection["byteOffset"]
        begin = perf_counter_ns()
        try:
            view = inspector(dict(files))
        except Exception as exc:
            failure = type(exc).__name__
            view = None
        setup = perf_counter_ns() - begin
        for repeat in (False, True):
            begin = perf_counter_ns()
            try:
                reply = (view.at(selection["file"], span["start"], span["end"], facts=key)
                         if view is not None else dict(error=failure))
            except Exception as exc:
                reply = dict(error=type(exc).__name__)
            elapsed = perf_counter_ns() - begin
            calls.append(dict(id=q["id"], repeat=repeat, setupNs=0 if repeat else setup,
                              requestNs=elapsed, answer=json.loads(encode(reply))))
    return calls


def summarize(panel, raw):
    scores = {}
    totals = {}
    groups = {}
    for reverse, name in enumerate(("forward", "reverse")):
        records = raw[name]
        if [(r["id"], r["repeat"]) for r in records] != [
                (q["id"], repeat) for q in (panel[::-1] if reverse else panel) for repeat in (False, True)]:
            raise ValueError("order")
        for r in records:
            groups.setdefault(r["id"], []).append(r["answer"])
    for q in panel:
        answers = groups[q["id"]]
        grades = [grade(q, answer, raw["fact"]) for answer in answers]
        changed = len(set(map(encode, answers))) != 1
        scores[q["id"]] = dict(grades=grades, unstable=changed)
        counts = totals.setdefault(q["policy"], Counter())
        first = grades[0]
        counts.update(["total", first["status"]])
        for field in ("missing_callee", "missing_return", "extra_callee", "extra_return",
                      "missingFields", "joint"):
            counts[field] += int(bool(first.get(field)))
        for field in ("location", "validCoordinates", "evidenceShape", "reasons", "call", "receiver", "intType"):
            counts["bad_" + field] += int(not first[field])
        counts["unstable"] += int(changed)
        counts["stableJoint"] += int(not changed and first.get("joint", False))
    return dict(totals=totals, scores=scores)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("freeze", "measure", "rescore"))
    parser.add_argument("--fact", choices=("receiver_constraints", "correlated_constraints"))
    parser.add_argument("--engine")
    args = parser.parse_args()
    panel = cases()
    path = ROOT / "panel.json"
    if args.mode == "freeze":
        save(path, panel)
        return
    if path.read_bytes() != encode(panel) + b"\n":
        raise ValueError("input drift")
    if not args.fact or not args.engine or len(args.engine) != 64 or set(args.engine) - set("0123456789abcdef"):
        raise ValueError("expected fact and SHA-256")
    if args.fact == "receiver_constraints" and args.engine != BASE:
        raise ValueError("baseline")
    stem = ROOT / (args.fact + "-" + args.engine)
    record = dict(fact=args.fact, engine=args.engine, panel=sha256(path.read_bytes()).hexdigest())
    if args.mode == "measure":
        from evaluation.cwe.replay import engine_digest
        from jstring import Inspector
        if engine_digest() != args.engine:
            raise ValueError("engine mismatch")
        for reverse, name in enumerate(("forward", "reverse")):
            record[name] = collect(panel, Inspector, args.fact, reverse)
        save(stem.with_suffix(".raw.json"), record)
    raw = json.loads(stem.with_suffix(".raw.json").read_bytes())
    if any(raw[k] != record[k] for k in ("fact", "engine", "panel")):
        raise ValueError("record mismatch")
    report = summarize(panel, raw)
    if args.mode == "measure":
        save(stem.with_suffix(".scores.json"), report)
    if stem.with_suffix(".scores.json").read_bytes() != encode(report) + b"\n":
        raise ValueError("score drift")
    print(json.dumps(report["totals"], sort_keys=True))


if __name__ == "__main__":
    main()
