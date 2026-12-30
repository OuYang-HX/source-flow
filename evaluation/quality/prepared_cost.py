"""Paired, synchronous multi-head unit review. See prepared_cost.md."""
import argparse
import gc
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns

# files, changed, warm disk cache, incremental syntax, match prepared mode
CELLS = {
    "small": (12, 3, False, False, True),
    "large": (300, 3, False, False, True),
    "local": (72, 3, False, False, True),
    "wide": (72, 36, False, False, True),
    "warm": (72, 3, True, False, True),
    "edit": (72, 3, False, True, True),
    "fallback": (72, 3, False, True, False),
}
HEADS = 4
ROUNDS = 64


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def corpus(name):
    count, changes, *_ = CELLS[name]
    base = {}
    for i in range(count):
        ext = ("py", "java", "js")[i % 3]
        note = ("# " if ext == "py" else "// ") + "brush stroke " * 100 + "\n"
        body = {
            "py": f"def width{i}(x): return x + 100\n",
            "java": f"class Draw{i} {{ int width{i}(int x){{return x + 100;}} }}\n",
            "js": f"function width{i}(x){{return x + 100;}}\n",
        }[ext]
        base[f"Draw{i}.{ext}"] = (note + body).encode()
    heads = []
    paths = list(base)
    for h in range(HEADS):
        head = base.copy()
        for j in range(changes):
            path = paths[(3 * h + j) % count]
            head[path] = base[path].replace(b"100", str(101 + h).encode())
        heads.append(head)
    snapshots = [base, *heads]
    require(sum(len(v) for s in snapshots for v in s.values()) <= 2**21, "size")
    require(len({tuple(s.items()) for s in snapshots}) == HEADS + 1, "head collision")
    return base, heads


def fingerprint(snapshot):
    return digest({p: v.decode() for p, v in snapshot.items()})


def check(report, base, head):
    changed = sorted(p for p in base if base[p] != head[p])
    items = report["items"]
    require(not report["sourceErrors"] and not report["mappingLimited"], "limited")
    require(report["mode"] == "units" and report["analyses"] == ["parameters"]
            and report["changedFiles"] == changed, "mode or changes")
    require(sorted(i["file"] for i in items) == sorted(base), "unit coverage")
    for item in items:
        edited = item["file"] in changed
        require(item["status"] == ("changed" if edited else "unchanged")
                and item["needsReview"] is edited, "unexpected status")
        for side in ("before", "after"):
            fact = item[side]["facts"]["parameters"]
            require(fact["complete"] is True and not fact.get("assumptions"), "incomplete")
    return digest(report)


def reference():
    from jstring.review import review
    frozen = {}
    for name, (_, _, warm, inc, _) in CELLS.items():
        base, heads = corpus(name)
        expected = [check(review(base, h, facts="parameters"), base, h) for h in heads]
        with TemporaryDirectory() as folder:
            cache = Path(folder) if warm else None
            if warm:
                seed(base, cache)
            for h, target in zip(heads, expected, strict=True):
                stats = {}
                r = review(base, h, facts="parameters", stats=stats,
                           incremental_syntax=inc, cache_dir=cache)
                require(check(r, base, h) == target, name)
                counters(name, stats)
        frozen[name] = dict(inputs=list(map(fingerprint, [base, *heads])), reports=expected)
    return frozen


def seed(base, cache):
    from jstring.review import review
    check(review(base, base, facts="parameters", cache_dir=cache), base, base)


def counters(name, stats):
    _, changed, warm, inc, _ = CELLS[name]
    hits = stats["cacheHits"]
    require(type(hits) is int and (hits > 0 if warm else hits == 0), "cache mode")
    require(stats.get("incrementalFiles", 0) == (changed if inc else 0), "edit mode")


def timed(fn, *args, **kwargs):
    start = perf_counter_ns()
    cpu = process_time_ns()
    result = fn(*args, **kwargs)
    return result, [perf_counter_ns() - start, process_time_ns() - cpu]


def series(name, prepared, target):
    from jstring.review import PreparedBase, review
    _, _, warm, inc, match = CELLS[name]
    base, heads = corpus(name)
    with TemporaryDirectory() as folder:
        cache = Path(folder) if warm else None
        if warm:
            seed(base, cache)
        gc.collect()
        opts = dict(facts="parameters", java_index="syntax", incremental_syntax=inc,
                    cache_dir=cache)
        setup = [0, 0]
        if prepared:
            opts["prepared_base"], setup = timed(
                PreparedBase, base, java_index="syntax", incremental_syntax=inc and match)
        calls = []
        for head, expected in zip(heads, target["reports"], strict=True):
            stats = {}
            report, elapsed = timed(review, base, head, stats=stats, **opts)
            actual = check(report, base, head)
            require(actual == expected, name + " report mismatch")
            counters(name, stats)
            calls.append(dict(ns=elapsed, digest=actual, stats=stats))
            del report
        require(list(map(fingerprint, [base, *heads])) == target["inputs"], "mutation")
        return dict(setup=setup, calls=calls)


def schedule():
    names = list(CELLS)
    for i in range(-1, ROUNDS):
        offset = (i // 2) % len(names)
        for j, name in enumerate(names[offset:] + names[:offset]):
            yield i, name, ("AB" if (i + j) % 2 == 0 else "BA")


def measure(path, frozen):
    with path.open("x") as stream:
        for i, name, order in schedule():
            row = dict(round=i, cell=name, order=order, reference=digest(frozen))
            for arm in order:
                row[arm] = series(name, arm == "B", frozen[name])
            print(encode(row), file=stream, flush=True)


def costs(name, data, prepared, expected):
    setup = data["setup"]
    calls = data["calls"]
    require(len(calls) == HEADS, "head count")
    for call, target in zip(calls, expected, strict=True):
        require(call["digest"] == target, "digest")
        counters(name, call["stats"])
    for pair in [setup, *(c["ns"] for c in calls)]:
        require(len(pair) == 2 and all(type(x) is int and x >= 0 for x in pair), "timer")
    require(setup[0] > 0 if prepared else setup == [0, 0], "setup")
    times = [c["ns"][0] for c in calls]
    require(min(times) > 0, "missing time")
    prefixes = {f"through{i}": setup[0] + sum(times[:i]) for i in range(1, HEADS)}
    return dict(**prefixes, setup=setup[0],
                total=setup[0] + sum(times), steady=median(times[1:]))


def audit(rows, frozen):
    pairs = {name: [] for name in CELLS}
    key = digest(frozen)
    for row, (i, name, order) in zip(rows, schedule(), strict=True):
        require((row["round"], row["cell"], row["order"], row["reference"])
                == (i, name, order, key), "schedule")
        a, b = (costs(name, row[k], k == "B", frozen[name]["reports"]) for k in "AB")
        if i >= 0:
            pairs[name].append((a, b))
    result = {}
    for name, samples in pairs.items():
        summary = dict(rounds=len(samples), matching=CELLS[name][-1])
        for field in samples[0][0]:
            summary[field] = dict(A_ns=median(a[field] for a, _ in samples),
                                  B_ns=median(b[field] for _, b in samples))
            if field != "setup":
                summary[field]["paired_A_over_B"] = median(
                    a[field] / b[field] for a, b in samples)
        result[name] = summary
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "run", "audit"])
    parser.add_argument("reference", type=Path)
    parser.add_argument("rows", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "freeze":
        frozen = reference()
        with args.reference.open("x") as stream:
            print(encode(frozen), file=stream)
        print(digest(frozen))
        return
    if args.rows is None:
        parser.error("rows path required")
    frozen = json.loads(args.reference.read_text())
    require(set(frozen) == set(CELLS), "cells")
    for name, record in frozen.items():
        base, heads = corpus(name)
        require(record["inputs"] == list(map(fingerprint, [base, *heads])), "inputs")
    if args.action == "run":
        require(frozen == reference(), "baseline drift")
        measure(args.rows, frozen)
    with args.rows.open() as stream:
        print(encode(audit(map(json.loads, stream), frozen)))


if __name__ == "__main__":
    main()
