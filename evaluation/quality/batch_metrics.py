"""Paired hot Inspector.decide_many measurements. See batch_metrics.md."""
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

ORDERS = ("AB", "BA") * 4


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def corpus():
    sources, groups = {}, {k: [] for k in ("number", "literal", "concat", "open")}
    local = []
    for unit in ("First", "Second"):
        file = unit + ".java"
        source = "class " + unit + " {\n"
        for i in range(12):
            expressions = (("int", f"{i} + 2"), ("String", f'"page{i}"'),
                           ("String", f'"part" + "{i}"'), ("int", f"x + {i}"))
            for key, (kind, expr) in zip(groups, expressions):
                source += f"  {kind} {key}{i}(int x) {{ return "
                start = len(source.encode())
                source += expr
                groups[key].append((file, start, len(source.encode()), "value"))
                source += "; }\n"
        for i in range(12):
            source += f"  int local{i}() {{ int n = {i}; return "
            start = len(source)
            source += "n + 1"
            if unit == "First":
                local.append((file, start, start + 5, "value"))
            source += "; }\n"
        sources[file] = source + "}\n"
    batches = {key: rows[:12] for key, rows in groups.items()}
    mixed = [row for quartet in zip(*groups.values()) for row in quartet]
    batches["mixed"] = [q for row in mixed[:12] for q in (row, (*row[:3], "syntax"))]
    batches["repeat"] = mixed[:4] * 6
    batches["files"] = [q for pair in zip(mixed[:12], mixed[48:60]) for q in pair]
    batches["local"] = local
    return sources, batches


def rows_of(results, count):
    rows = [item.to_dict() for item in results]
    if len(rows) != count:
        raise ValueError(f"expected {count} rows, got {len(rows)}")
    for row in rows:
        if not isinstance(row["reason"], str) or not row["reason"]:
            raise ValueError("missing status")
    return rows


def sample(view, requests, expected, clock=perf_counter_ns):
    start = clock()
    results = view.decide_many(requests)
    elapsed = clock() - start
    rows = rows_of(results, len(expected))
    if encode(rows) != encode(expected):
        index = next(i for i, pair in enumerate(zip(rows, expected))
                     if encode(pair[0]) != encode(pair[1]))
        raise ValueError(f"batch differs from single at row {index}")
    if elapsed <= 0:
        raise ValueError("nonpositive duration")
    return elapsed


def worker(root):
    root = Path(root).resolve(strict=True)
    if (root / "typedbridge" / "jstring").is_dir():
        root /= "typedbridge"
    sys.path.insert(0, str(root))
    from jstring import inspection
    if not Path(inspection.__file__).resolve().is_relative_to(root):
        raise ImportError("wrong engine root")
    sources, batches = corpus()
    refs, hot = {}, {}
    for key, specs in batches.items():
        single = inspection.Inspector(dict(sources))
        refs[key] = rows_of((single.decide(inspection.Request(*q)) for q in specs), len(specs))
        for row, (file, a, b, fact) in zip(refs[key], specs):
            answer = row["answer"]
            complete = answer["facts"][fact]["complete"]
            if (answer["file"] != file or answer["byteOffset"] != dict(start=a, end=b)
                    or type(complete) is not bool
                    or row["reason"] != ("solved" if complete else "indeterminate")):
                raise ValueError(f"misaligned or inconsistent single {key} at {file}:{a}")
        hot[key] = inspection.Inspector(dict(sources)), tuple(inspection.Request(*q) for q in specs)
    print(encode(refs), flush=True)
    for line in sys.stdin:
        key = line.strip()
        print(sample(*hot[key], refs[key]), flush=True)


def paired(read, report):
    sources, batches = corpus()
    report.update(inputs_sha256=digest([sources, batches]), orders=ORDERS, cases={})
    for side in "AB":
        report["stage"] = side + " singles"
        refs = read(side, None)
        if refs.keys() != batches.keys() or any(len(refs[k]) != len(v) for k, v in batches.items()):
            raise ValueError("incomplete reference set")
        report[side] = digest(refs)
        if side == "A":
            baseline = encode(refs)
            report["statuses"] = {k: dict(Counter(r["reason"] for r in rows))
                                  for k, rows in refs.items()}
        elif encode(refs) != baseline:
            raise ValueError("single decisions differ between roots")
    totals = {s: [0] * len(ORDERS) for s in "AB"}
    for key, specs in batches.items():
        times = report["cases"][key] = dict(rows=len(specs), A=[], B=[])
        for i, order in enumerate(("AB", *ORDERS), -1):
            for side in order:
                report["stage"] = f"{key} round {i} {side}"
                ns = read(side, key)
                if type(ns) is not int or ns <= 0:
                    raise ValueError("bad timer response")
                if i >= 0:
                    times[side].append(ns)
                    totals[side][i] += ns
    for case in [*report["cases"].values(), totals]:
        case["median_A_over_B"] = median(a / b for a, b in zip(case["A"], case["B"]))
    report.update(total_ns=totals, stage="complete", ok=True)


def main(a, b):
    children, report = {}, dict(ok=False, roots=[a, b])
    try:
        for side, root in zip("AB", (a, b)):
            children[side] = subprocess.Popen(
                [sys.executable, "-B", "-P", __file__, "--worker", root],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

        def read(side, key):
            child = children[side]
            if key:
                print(key, file=child.stdin, flush=True)
            line = child.stdout.readline()
            if not line:
                raise RuntimeError(f"{side} stopped, see stderr")
            return json.loads(line)

        paired(read, report)
    except Exception as error:
        report["error"] = repr(error)
    finally:
        for child in children.values():
            child.kill()
            child.wait()
            child.stdin.close()
            child.stdout.close()
    print(encode(report))
    return int(not report["ok"])


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: batch_metrics.py BASE_ROOT CANDIDATE_ROOT")
    if sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        sys.exit(main(*sys.argv[1:]))
