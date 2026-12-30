"""Read-only receiver lookup panel. Only measure() needs the public source inspector."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

MANIFEST = "32ecd5d70c3f5e5470fd9e8f4fbb6093c80f54868b0839d11ee829ddc46fddd5"
KNOWN = {"direct", "extended"}
CONTROLS = {"ill-formed", "missing", "open", "no-normal"}


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def engine_digest(folder):
    code = sha256()
    for path in sorted(folder.rglob("*.py"), key=lambda p: p.relative_to(folder).as_posix()):
        name = path.relative_to(folder).as_posix()
        checksum = sha256(path.read_text(encoding="utf8").encode()).hexdigest()
        code.update(json.dumps([name, checksum], separators=(",", ":")).encode() + b"\n")
    return code.hexdigest()


def panel():
    raw = Path(__file__).with_suffix(".json").read_bytes()
    if sha256(raw).hexdigest() != MANIFEST:
        raise ValueError("panel changed")
    rows = json.loads(raw)
    if digest(rows) != MANIFEST or len(rows) != 167:
        raise ValueError("unexpected registration shape")
    return rows


def _same_position(answer, label):
    return (label is not None and type(answer) is dict and answer.get("file") == label["file"]
            and type(answer.get("line")) is int and answer["line"] == label["line"]
            and encode(answer.get("byteOffset")) == encode(label["byteOffset"]))


def _roles(evidence, loc):
    return sorted(str(v.get("role", "")) for v in evidence if _same_position(v, loc))


def grade(query, answer):
    expected = query["policy"] in KNOWN
    flags = Counter(queries=1)
    flags["expected" if expected else "controls"] += 1
    issues = []
    seen = {}

    def done(result):
        flags[result] += 1
        return dict(outcome=result, counts=dict(flags), issues=issues, matches=seen)

    if type(answer) is not dict or "error" in answer:
        return done("queryError")
    if not _same_position(answer, query["selection"]):
        issues.append("selection")
    scope = answer.get("scope")
    if type(scope) is not list or scope[-2:] != query["scope"]:
        issues.append("scope")
    facts = answer.get("facts")
    fact = facts.get("inferred_constraints") if type(facts) is dict else None
    if type(fact) is not dict or type(fact.get("complete")) is not bool:
        return done("missingFact")
    evidence = fact.get("evidence")
    if type(evidence) is not list or not all(type(v) is dict for v in evidence):
        evidence = []
        issues.append("evidence-shape")
    why = fact.get("reasons")
    if type(why) is not list or bool(why) == fact["complete"]:
        issues.append("explanation")
    for label in ("binder", "receiver", "declaration", "selection", "result"):
        seen[label] = _roles(evidence, query[label])
    for key in ("binder", "receiver"):
        if query[key] is not None:
            flags[key + "Expected"] += 1
            if seen[key]:
                flags[key + "Located"] += 1
    methods = [v for v in evidence if v.get("role") == "callee"]
    returns = [v for v in evidence if v.get("role") == "return"]
    if not fact["complete"]:
        if fact.get("interval") is not None or fact.get("values") is not None:
            issues.append("residual")
        if methods:
            flags["unresolvedWithCallee"] += 1
        if issues:
            return done("invalidUnknown")
        return done("miss" if expected else "withheld")

    limits = fact.get("interval")
    vals = fact.get("values")
    if not expected:
        # A sound union over several possible implementations must not be
        # silently accepted or classified as a single-target assertion.
        if query["policy"] == "open" and type(limits) is dict:
            singleton = (limits.get("lower") is not None and limits.get("lower") == limits.get("upper"))
            if not singleton and not (type(vals) is list and len(vals) == 1):
                return done("reviewUnion")
        return done("overclaim")

    value = query["value"]
    exact = (encode(limits) == encode(dict(lower=value, upper=value)) and encode(vals) == encode([value]))
    if exact:
        flags["exactValue"] += 1
    elif type(limits) is dict:
        low, high = limits.get("lower"), limits.get("upper")
        if ((type(low) is int and low > value) or (type(high) is int and high < value)
                or (type(vals) is list and not any(type(v) is int and v == value for v in vals))):
            issues.append("excluded-value")
        else:
            issues.append("imprecise-value")
    else:
        issues.append("missing-value")
    if fact.get("storageType") != "int":
        flags["missingOrOtherType"] += 1
    if "call" not in seen["selection"]:
        issues.append("call-position")
    else:
        flags["rightCall"] += 1
    if len(methods) != 1 or not _same_position(methods[0], query["declaration"]):
        issues.append("wrong-target" if methods else "missing-target")
    else:
        flags["rightTarget"] += 1
    if len(returns) != 1 or not _same_position(returns[0], query["result"]):
        issues.append("wrong-return" if returns else "missing-return")
    else:
        flags["rightReturn"] += 1
    return done("different" if issues else "strict")


def score(rows, answers):
    totals, policies, families, details = Counter(), {}, {}, {}
    for scene in rows:
        family = families.setdefault(scene["family"], Counter())
        for q in scene["queries"]:
            policy = policies.setdefault(q["policy"], Counter())
            graded = grade(q, answers.get(q["id"]))
            for bag in (totals, policy, family):
                bag.update(graded["counts"])
                bag.update("issue-" + issue for issue in graded["issues"])
            details[q["id"]] = dict(**graded, policy=q["policy"], family=scene["family"])
    return dict(totals=totals, policies=policies, families=families, details=details)


def timing(values):
    items = sorted(values)
    n = len(items)
    if not items:
        return dict(n=0)
    return dict(n=n, total=sum(items), p50=items[(n-1)//2], p95=items[(95*n-1)//100], peak=items[-1])


def measure(engine, reverse=False):
    import jstring

    root = Path(jstring.__file__).parent
    if engine_digest(root) != engine:
        raise ValueError("unregistered engine")
    rows = panel()
    answers, changes, ns = {}, {}, {}
    for scene in rows[::-1] if reverse else rows:
        files = list(scene["files"].items())
        start = perf_counter_ns()
        try:
            view = jstring.Inspector(dict(files[::-1] if reverse else files))
        except Exception as exc:
            for q in scene["queries"]:
                answers[q["id"]] = dict(error=type(exc).__name__)
            continue
        setup = perf_counter_ns() - start
        order = scene["queries"][::-1] if reverse else scene["queries"]
        first = {}

        def ask(q):
            where = q["selection"]
            try:
                span = where["byteOffset"]
                return view.at(where["file"], span["start"], span["end"], facts="inferred_constraints")
            except Exception as exc:
                return dict(error=type(exc).__name__)

        for i, q in enumerate(order):
            key = q["id"]
            start = perf_counter_ns()
            response = ask(q)
            elapsed = perf_counter_ns() - start
            first[key] = response
            answers[key] = json.loads(encode(response))
            ns[key] = dict(setupNs=setup if i == 0 else None, queryNs=elapsed)
        for q in order[::-1]:
            key = q["id"]
            start = perf_counter_ns()
            check = ask(q)
            ns[key]["repeatNs"] = perf_counter_ns() - start
            if encode(check) != encode(answers[key]):
                changes.setdefault(key, {})["repeat"] = check
            if encode(first[key]) != encode(answers[key]):
                changes.setdefault(key, {})["modified"] = first[key]
    if digest(rows) != MANIFEST or engine_digest(root) != engine:
        raise ValueError("source or engine changed")
    return dict(manifest=MANIFEST, engine=engine, reverse=reverse, answers=answers,
                answerDigest=digest(answers), scores=score(rows, answers), ns=ns, changes=changes,
                firstNs=timing(v["setupNs"] + v["queryNs"] for v in ns.values() if v["setupNs"] is not None),
                laterNs=timing(v["queryNs"] for v in ns.values() if v["setupNs"] is None),
                repeatNs=timing(v["repeatNs"] for v in ns.values()))


def rescore(file):
    raw = Path(file).read_bytes()
    data = json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
    if data["manifest"] != MANIFEST or data["answerDigest"] != digest(data["answers"]):
        raise ValueError("measurement changed")
    if encode(score(panel(), data["answers"])) != encode(data["scores"]):
        raise ValueError("score changed")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--rescore", type=Path)
    args = parser.parse_args()
    if args.rescore:
        result = rescore(args.rescore)
    elif args.engine and args.out:
        result = measure(args.engine, args.reverse)
        with args.out.open("xb") as stream:
            stream.write(encode(result))
    elif not args.engine and not args.out and not args.reverse:
        rows = panel()
        print(MANIFEST, len(rows), sum(len(x["queries"]) for x in rows))
        return
    else:
        parser.error("measurement requires an engine digest and a new file")
    print(json.dumps(dict(engine=result["engine"], reverse=result["reverse"], digest=result["answerDigest"],
                          totals=result["scores"]["totals"], firstNs=result["firstNs"],
                          laterNs=result["laterNs"], repeatNs=result["repeatNs"],
                          changes=len(result["changes"])), sort_keys=True))


if __name__ == "__main__":
    main()
