"""Offline paired review of Java dispatch under explicit finite teaching examples.

No Java compiler, JVM or execution of the collected expressions is involved.
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


ENGINES = {
    "pathsrelease": "e66ac9693f1e31cba5302d606ca8cebceb41a69279a987ce58c43d8bd43d7e98",
    "split28": "632cc380849a197b2b32c48c5b53531a82bd96e33837e5ae445eb2806091d8af",
    "leaf28": "a81868c323db4680dd6182be4730fa988e7ef166658225540261415f7b7e310c",
}
MANIFEST = "c7a4b7085ad193288703156c78752a5053636172a5bf29216cb5f7bbbfe6af55"
REGISTRATION = "d62fca909342c5897af42e09ffb00d3aa5e8d494bac9be3dcddde93741adeeac"
PANEL = Path(__file__).with_suffix(".json")
RESULTS = Path(__file__).parent / "results" / "dispatch_review"


def _encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _digest(data):
    return sha256(data).hexdigest()


def _same(a, b, where):
    if _encode(a) != _encode(b):
        raise ValueError("changed data in " + where)


def panel():
    raw = PANEL.read_bytes()
    _same(_digest(raw), MANIFEST, "inputs and expectations")
    rows = json.loads(raw)
    _same(len({r["tag"] for r in rows}), 340, "snapshots")
    _same(sum(len(r["queries"]) for r in rows), 527, "locations")
    for row in rows:
        for pick, start, end in row["queries"]:
            _same(row["code"].encode()[start:end].decode(), pick, "byte coordinates")
    return rows


def _engine(root):
    code = sha256()
    for path in sorted(root.rglob("*.py")):
        name = path.relative_to(root).as_posix()
        digest = _digest(path.read_text(encoding="utf8").encode())
        code.update(json.dumps([name, digest], separators=(",", ":")).encode() + b"\n")
    return code.hexdigest()


def _ask(view, selection, fact):
    try:
        return view.at("Canvas.java", selection[1], selection[2], facts=fact)["facts"][fact]
    except Exception as exc:
        # Preserve exception type. Fresh runs never expose a device-specific message.
        return dict(error=type(exc).__name__)


def _snapshot(inspector, row, reverse):
    start = perf_counter_ns()
    view = inspector({"Canvas.java": row["code"]})
    setup = perf_counter_ns() - start

    def extra():
        return {key: _ask(view, row["queries"][0], key) for key in ("integer_state", "state")}

    if reverse:
        pre = extra()
    indices = list(range(len(row["queries"])))
    results = {}
    for i in indices[::-1] if reverse else indices:
        selection = row["queries"][i]
        start = perf_counter_ns()
        answer = _ask(view, selection, "inferred_constraints")
        duration = perf_counter_ns() - start
        results[str(i)] = dict(ns=duration, answer=json.loads(_encode(answer)))
    after = extra()
    changes = []
    for i in indices if reverse else indices[::-1]:
        start = perf_counter_ns()
        answer = _ask(view, row["queries"][i], "inferred_constraints")
        entry = results[str(i)]
        entry["warmNs"] = perf_counter_ns() - start
        if _encode(answer) != _encode(entry["answer"]):
            changes.append([i, answer])
    if reverse and _encode(pre) != _encode(after):
        changes.append(["pre", pre])
    return dict(setup=setup, results=results, extras=after, changes=changes)


def measure(arm, reverse):
    import jstring

    root = Path(jstring.__file__).parent
    _same(_engine(root), ENGINES[arm], "engine")
    rows = panel()
    answers = {r["tag"]: _snapshot(jstring.Inspector, r, reverse)
               for r in (rows[::-1] if reverse else rows)}
    _same(_engine(root), ENGINES[arm], "engine after collection")
    return answers


def classify(row, fact):
    """Apply only to the predeclared first selection. Others are order controls."""
    if "error" in fact:
        return "error"
    if not row["valid"]:
        return "bad" if fact["complete"] else "withheld"
    if fact["complete"] is not True:
        return "miss"
    low, high = (fact["interval"][k] for k in ("lower", "upper"))
    values = fact.get("values")
    expected = row["values"]
    if ((low is not None and low > min(expected)) or (high is not None and high < max(expected))
            or (values and not set(expected) <= set(values))):
        return "wrong"
    if (low != min(expected) or high != max(expected)
            or values is not None and sorted(values) != sorted(expected)):
        return "broad"
    return "exact"


def _returns(row, fact):
    code = row["code"].encode()
    found = []
    for step in fact.get("evidence", []):
        if step["role"] == "return":
            pos = step["byteOffset"]
            found.append((step.get("file"), pos["start"], pos["end"]))
    operand = row["expected"].encode()
    start = code.index(b"return " + operand + b";") + len(b"return ")
    return found == [("Canvas.java", start, start + len(operand))]


def _projection(record):
    return {name: dict(answers=[info["results"][str(i)]["answer"]
                               for i in range(len(info["results"]))], extras=info["extras"])
            for name, info in record.items()}


def _stats(values):
    ts = sorted(values)
    n = len(ts)
    return dict(n=n, p50=ts[(n - 1) // 2], p95=ts[(95 * n - 1) // 100], total=sum(ts), maximum=ts[-1])


def score(record):
    rows = panel()
    _same(sorted(record), sorted(row["tag"] for row in rows), "snapshot keys")
    results, coverage, changed = {}, {}, {}
    counts = Counter()
    missing_type = []
    latency = {"all": [], "ordinary": [], "depth": [], "stack": [], "count": []}
    warm = []
    for row in rows:
        name = row["tag"]
        data = record[name]
        queries = data["results"]
        _same(sorted(queries), sorted(str(i) for i in range(len(row["queries"]))), name)
        primary = queries["0"]["answer"]
        results[name] = classify(row, primary)
        counts[results[name]] += 1
        if row["expected"]:
            coverage[name] = _returns(row, primary)
        if row["valid"] and primary.get("complete") and primary.get("storageType") is None:
            missing_type.append(name)
        if data["changes"]:
            changed[name] = data["changes"]
        subgroup = next((g for g in ("depth", "stack", "count") if name.startswith(g + "-")), "ordinary")
        for info in queries.values():
            latency["all"].append(info["ns"])
            latency[subgroup].append(info["ns"])
            warm.append(info["warmNs"])
    summary = dict(counts=dict(counts), answerDigest=_digest(_encode(_projection(record))),
                   exactReturnSpans=sum(coverage.values()), checkedReturnSpans=len(coverage),
                   missingStaticTypes=missing_type, changes=changed,
                   firstNs={name: _stats(v) for name, v in latency.items()}, repeatNs=_stats(warm))
    return summary, results


def _load(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data)


def history():
    lock = RESULTS / "registration" / "lock.sha256"
    _same(_digest(lock.read_bytes()), REGISTRATION, "registration")
    for entry in lock.read_text(encoding="ascii").splitlines():
        digest, name = entry.split("  ")
        # Source diffs are outside this public data archive. Preserve their registered digests.
        if name.endswith(".diff"):
            continue
        path = PANEL if name == "manifest.json" else lock.parent / (name + ".txt.gz" if name.endswith(".py") else name)
        raw = path.read_bytes()
        _same(_digest(gzip.decompress(raw) if name.endswith(".py") else raw), digest, name)
    data = dict(registration=REGISTRATION, manifest=MANIFEST, engines=ENGINES, measurements={})
    verdicts = {}
    for arm in ENGINES:
        pair = []
        for order in ("forward", "reverse"):
            name = f"{arm}-{order}.json.gz"
            path = RESULTS / name
            record = _load(path)
            summary, detail = score(record)
            compressed = path.read_bytes()
            _same(gzip.decompress(compressed) == _encode(record), True, name)
            summary.update(compressedSha256=_digest(compressed), rawSha256=_digest(_encode(record)))
            data["measurements"][name] = summary
            pair.append(_projection(record))
            if order == "forward":
                verdicts[arm] = detail
        _same(pair[0], pair[1], arm + " order")
    before, after, optimized = (verdicts[k] for k in ENGINES)
    data["paired"] = dict(Counter(before[k] + " -> " + after[k] for k in before))
    data["details"] = {k: [before[k], after[k], optimized[k]] for k in before}
    for order in ("forward", "reverse"):
        split, leaf = (_projection(_load(RESULTS / f"{arm}-{order}.json.gz")) for arm in ("split28", "leaf28"))
        _same(split, leaf, order + " optimization")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=ENGINES)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rescore", type=Path)
    args = parser.parse_args()
    if args.rescore:
        result = _load(args.rescore)
    elif args.arm and args.out:
        result = measure(args.arm, args.reverse)
        with args.out.open("xb") as stream:
            stream.write(_encode(result))
    elif not (args.arm or args.out or args.reverse):
        recomputed = history()
        _same(recomputed, json.loads((RESULTS / "history.json").read_bytes()), "recorded history")
        print(json.dumps(recomputed["paired"], sort_keys=True))
        for name, item in recomputed["measurements"].items():
            print(name, item["answerDigest"], item["counts"])
        return
    else:
        parser.error("measurement requires --arm and --out")
    print(json.dumps(score(result)[0], sort_keys=True))


if __name__ == "__main__":
    main()
