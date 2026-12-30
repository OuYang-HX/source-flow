"""Static invocation evidence on a fixed panel. No Java compiler, imports or execution."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


MANIFEST = "1950344acfdc11c3dc4482fc9150c80962def25ecd1261508a9f1e441cbc6e2d"
BASELINE = "ab35c7b7e50c314df2f9615d58861b728e7332d64bb8757a2ccf87ee14562af8"
FACT = "inferred_constraints"


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def digest(data):
    return sha256(encode(data)).hexdigest()


def engine_digest(root):
    h = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda f: f.relative_to(root).as_posix()):
        name = path.relative_to(root).as_posix()
        checksum = sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
        h.update(json.dumps([name,checksum],separators=(",",":")).encode()+b"\n")
    return h.hexdigest()


def panel():
    b = Path(__file__).with_suffix(".json").read_bytes()
    if sha256(b).hexdigest() != MANIFEST:
        raise ValueError("panel bytes changed")
    rows = json.loads(b)
    if digest(rows) != MANIFEST or len(set(r["id"] for r in rows)) != len(rows):
        raise ValueError("inconsistent labels")
    return rows


def _point(node):
    if type(node) is not dict or type(node.get("byteOffset")) is not dict:
        return None
    span = node["byteOffset"]
    result = node.get("file"),node.get("line"),span.get("start"),span.get("end")
    if (type(result[0]) is str and all(type(i) is int for i in result[1:])
            and result[1] > 0 and 0 <= result[2] < result[3]):
        return result
    return None


def _numbers(trace, values):
    declared = any(trace.get(k) is not None for k in ("values","interval","value"))
    if trace.get("complete") is not True:
        return "residual" if declared else "unknown"
    if not values:
        return "false-completion"
    span = trace.get("interval")
    if type(span) is not dict or not {"lower","upper"} <= set(span):
        return "missing-bounds"
    lo,hi = span["lower"],span["upper"]
    if (any(n is not None and type(n) is not int for n in (lo,hi))
            or lo is not None and hi is not None and lo > hi):
        return "invalid-bounds"
    if lo is not None and lo > min(values) or hi is not None and hi < max(values):
        return "narrow"
    tight = (lo,hi) == (min(values),max(values))
    basis, supplied = trace.get("basis"),trace.get("values")
    if basis == "finite":
        if (type(supplied) is not list or not supplied or any(type(x) is not int for x in supplied)
                or len(set(supplied)) != len(supplied)):
            return "invalid-set"
        if not set(values) <= set(supplied):
            return "narrow"
        if (lo is not None and min(supplied) < lo) or (hi is not None and max(supplied) > hi):
            return "disagreement"
        return "exact" if tight and sorted(supplied) == values else "wide"
    if basis == "narrower" and supplied is None:
        return "exact" if tight and hi-lo+1 == len(values) else "wide"
    return "invalid-basis"


def grade(row, answer):
    """Check advice on every selected byte span, not just the scalar result."""
    goal = row["expected"]
    group = goal["boundary"] or "closed"
    notes, stats = set(), Counter(queries=1)
    stats[group] += 1
    aligned = _point(answer) == _point(row["selection"])
    if not aligned:
        notes.add("unaligned")
    facts = answer.get("facts") if type(answer) is dict else None
    report = facts.get(FACT) if type(facts) is dict else None
    if type(report) is not dict:
        notes.add("no-fact")
        report = {}
    full,why = report.get("complete"),report.get("reasons")
    if (type(full) is not bool or type(why) is not list or bool(why)==full
            or any(type(message) is not str or not message for message in why)):
        notes.add("shape")
    expected = {k:{(p["role"], _point(p)) for p in v} for k,v in goal["locations"].items()}
    must = expected["required"] | expected["inner"]
    allowed = set().union(*expected.values())
    actual = set()
    evidence = report.get("evidence",[])
    if type(evidence) is not list:
        evidence = []
        notes.add("evidence-shape")
    for entry in evidence:
        spot = _point(entry)
        if not spot or type(entry.get("role")) is not str:
            notes.add("evidence-shape")
            continue
        if aligned and entry["role"] in ("call","callee","return"):
            actual.add((entry["role"],spot))
    for kind, entries in expected.items():
        for p in entries:
            token = kind+"-"+p[0]
            stats[token+"-total"] += 1
            stats[token+"-hit"] += int(p in actual)
    for p in must-actual:
        notes.add("missing-"+("required" if p in expected["required"] else "inner")+"-"+p[0])
    for role,spot in actual-allowed:
        notes.add("outside-"+role)
        stats["extra-"+role] += 1
    numeric = _numbers(report, goal["values"])
    if numeric != ("unknown" if goal["boundary"] else "exact"):
        notes.add(numeric)
    found, wanted = report.get("storageType"),goal["storageType"]
    if found is not None and wanted is not None and wanted != found:
        notes.add("wrong-storage")
    if goal["boundary"]:
        stats["protect"] += 1
        if found is not None:
            stats["returned-type-hint"] += 1
        if full is False and not notes:
            stats["withheld"] += 1
            stats[group+"-withheld"] += 1
    else:
        if found is None:
            notes.add("missing-storage")
        if full is True and report.get("kind")!="integer":
            notes.add("wrong-kind")
        if report.get("unresolvedCall") is True:
            notes.add("unresolved-call")
        stats["numeric-"+numeric] += 1
        if found == wanted:
            stats["storage-hit"] += 1
        if not notes:
            stats["strict"] += 1
            if expected["decision"] <= actual:
                stats["including-decisions"] += 1
                if expected["optional"] <= actual:
                    stats["all-evaluated"] += 1
    if notes & {"narrow","disagreement","wrong-storage","false-completion","residual",
                "outside-callee","outside-return"}:
        stats["overclaim"] += 1
    return dict(group=group, issues=sorted(notes), counts=dict(stats),
                missing=sorted(must-actual), extra=sorted(actual-allowed))


def score(rows, answers):
    totals, groups, details = Counter(),{},{}
    for row in rows:
        answer = grade(row,answers.get(row["id"]))
        details[row["id"]] = answer
        for summary in (totals,groups.setdefault(row["applicability"],Counter())):
            summary.update(answer["counts"])
            summary.update("issue-"+n for n in answer["issues"])
    return dict(totals=dict(totals), groups={g:dict(c) for g,c in groups.items()},details=details)


def _stats(times):
    t = sorted(times)
    return (dict(n=len(t),total=sum(t),p50=t[(len(t)-1)//2],p95=t[(len(t)*95-1)//100])
            if t else dict(n=0))


def run(engine,reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    if engine_digest(root) != engine:
        raise ValueError("engine not as registered")
    rows = panel()
    first,changes,timing = {},{},{}
    for row in (reversed(rows) if reverse else rows):
        ident,point = row["id"],row["selection"]
        def ask(view):
            return view.at(point["file"], **point["byteOffset"], facts=FACT)
        try:
            t = perf_counter_ns()
            view = jstring.Inspector(row["sources"])
            a = ask(view)
            elapsed = perf_counter_ns()-t
            first[ident] = json.loads(encode(a))
            t = perf_counter_ns()
            b = ask(view)
            again = perf_counter_ns()-t
            timing[ident] = dict(initial=elapsed,repeat=again)
            if encode(first[ident]) != encode(b) or encode(first[ident]) != encode(a):
                changes[ident]=dict(repeated=b,retained=a)
        except Exception as exc:
            errors = changes if ident in first else first
            errors[ident] = dict(error=type(exc).__name__)
    if engine_digest(root) != engine or digest(rows) != MANIFEST:
        raise ValueError("engine or inputs changed")
    return dict(engine=engine,manifest=MANIFEST,reverse=reverse,answers=first,changes=changes,
                answerDigest=digest(first),scores=score(rows,first),ns=timing,
                initialNs=_stats(t["initial"] for t in timing.values()),
                repeatNs=_stats(t["repeat"] for t in timing.values()))


def rescore(file):
    b = Path(file).read_bytes()
    if b.startswith(b"\x1f\x8b"):
        b = gzip.decompress(b)
    raw = json.loads(b)
    if raw["manifest"] != MANIFEST or digest(raw["answers"]) != raw["answerDigest"]:
        raise ValueError("raw answers changed")
    expected = score(panel(),raw["answers"])
    if digest(expected) != digest(raw["scores"]):
        raise ValueError("unexpected score")
    return raw


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine")
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--out", type=Path)
    p.add_argument("--rescore", type=Path)
    args = p.parse_args()
    if args.rescore:
        result = rescore(args.rescore)
    elif args.engine and args.out:
        result = run(args.engine,args.reverse)
        with args.out.open("xb") as stream:
            stream.write(encode(result))
    elif not args.engine and not args.out:
        print(len(panel()),MANIFEST)
        return
    else:
        p.error("measurement needs an engine checksum and output file")
    print(json.dumps(dict(answers=result["answerDigest"],changes=len(result["changes"]),
                          counts=result["scores"]["totals"],initialNs=result["initialNs"],
                          repeatNs=result["repeatNs"]),sort_keys=True))


if __name__ == "__main__":
    main()
