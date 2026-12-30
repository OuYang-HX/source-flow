"""Warm, paired kernel timings for synthetic, already parsed Boolean tuples.

python -m evaluation.quality.boolean_cost measure > raw.json
python -m evaluation.quality.boolean_cost summarize raw.json

The scalar reference is naive Python, not a previous product version.
No parsing, source analysis, or end-to-end performance is measured.
"""
import argparse
import json
import math
import platform
import statistics
import time
from itertools import product
from pathlib import Path

from jstring.boolean_domain import solve

PAIRS = 8
METHODS = ("scalar", "bitset")
LABELS = {False: "false", True: "true", None: "null"}


def evaluate(node, row):
    op, arg = node[:2]
    if op == "input":
        return row[arg]
    if op == "constant":
        return arg
    a = evaluate(arg, row)
    if op == "not":
        return None if a is None else not a
    if op == "is":
        return a is node[2]
    b = evaluate(node[2], row)
    if op == "and":
        return False if a is False or b is False else (None if None in (a, b) else True)
    if op == "or":
        return True if a is True or b is True else (None if None in (a, b) else False)
    if op in ("eq", "ne"):
        return None if None in (a, b) else ((a == b) == (op == "eq"))
    raise ValueError(op)


def scalar(formula, nullable):
    axes = [(False, True, None) if flag else (False, True) for flag in nullable]
    counts = dict.fromkeys(LABELS.values(), 0)
    witnesses = dict.fromkeys(counts)
    values = []
    for row in product(*axes):
        value = evaluate(formula, row)
        values.append(value)
        label = LABELS[value]
        counts[label] += 1
        if witnesses[label] is None:
            witnesses[label] = list(row)

    # Adjacent alternatives on one axis suffice by transitivity.
    essential = []
    stride = len(values)
    for index, axis in enumerate(axes):
        block = stride
        stride //= len(axis)
        if any(values[i] is not values[i + stride]
               for start in range(0, len(values), block)
               for i in range(start, start + block - stride)):
            essential.append(index)
    verdict = "mixed"
    for label, count in counts.items():
        if count == len(values):
            verdict = "always-" + label
    return dict(counts=counts, witnesses=witnesses, essential=essential, verdict=verdict)


def cases():
    x, y = ("input", 0), ("input", 1)
    yield "tiny", (False,), ("not", x), 512
    yield "cancel", (False, False), ("or", ("and", x, y), ("and", x, ("not", y))), 256
    yield "constant", (True, False, True), (
        "or", ("is", x, None), ("or", x, ("not", x))), 128

    for name, flags, batch in (
        ("binary8", (False,) * 8, 8),
        ("mixed10", (True, False) * 5, 2),
        ("nullable10", (True,) * 10, 1),
        ("binary16", (False,) * 16, 1),
    ):
        # Fold disjoint two-input terms, alternating comparison polarity.
        expr = ("and", x, ("not", y))
        for i in range(2, len(flags), 2):
            a, b = ("input", i), ("input", i + 1)
            term = ("or", a, ("not", b)) if i % 4 else ("and", ("not", a), b)
            expr = ("eq" if i % 4 else "ne", expr, term)
        yield name, flags, expr, batch


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def check(actual, expected):
    if actual != expected or canonical(actual) != canonical(expected):
        raise ValueError("inconsistent result or protocol")


def spec(name, flags, formula, batch):
    return dict(name=name, nullable=list(flags), formula=json.loads(canonical(formula)),
                rows=math.prod(3 if flag else 2 for flag in flags), batch=batch)


def order(pair):
    return list(METHODS if pair % 2 == 0 else reversed(METHODS))


def measure():
    methods = dict(scalar=scalar, bitset=solve)
    records = []
    for name, flags, formula, batch in cases():
        expected = scalar(formula, flags)
        check(solve(formula, flags), expected)
        samples = []
        for pair in range(PAIRS):
            for method in order(pair):
                run = methods[method]
                start = time.perf_counter_ns()
                results = [run(formula, flags) for _ in range(batch)]
                elapsed = time.perf_counter_ns() - start
                for result in results:
                    check(result, expected)
                samples.append(dict(pair=pair, method=method, elapsed_ns=elapsed,
                                    result=results[0]))
                del results
        records.append(dict(spec=spec(name, flags, formula, batch), samples=samples))
    return dict(version=1, pairs=PAIRS, python=platform.python_version(),
                machine=platform.machine(), system=platform.system(), cases=records)


def stats(values):
    return dict(median=statistics.median(values),
                p95=sorted(values)[math.ceil(.95 * len(values)) - 1])


def summarize(raw):
    check(raw["version"], 1)
    check(raw["pairs"], PAIRS)
    summary = {}
    for record, case in zip(raw["cases"], cases(), strict=True):
        name, flags, formula, batch = case
        check(record["spec"], spec(*case))
        expected = scalar(formula, flags)
        times = {key: [] for key in METHODS}
        schedule = ((i, key) for i in range(PAIRS) for key in order(i))
        for sample, (pair, method) in zip(record["samples"], schedule, strict=True):
            elapsed = sample["elapsed_ns"]
            if type(elapsed) is not int or elapsed <= 0:
                raise ValueError("invalid batch duration")
            check(sample, dict(pair=pair, method=method, elapsed_ns=elapsed, result=expected))
            times[method].append(elapsed / batch)
        ratios = [a / b for a, b in zip(times["scalar"], times["bitset"], strict=True)]
        summary[name] = dict(rows=record["spec"]["rows"], batch=batch,
                             ns_per_call={k: stats(v) for k, v in times.items()},
                             paired_scalar_over_bitset=stats(ratios))
    return dict(scope="parsed tuple kernel only", baseline="naive scalar Python reference",
                pairs=PAIRS, p95="nearest rank across batches", cases=summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("measure")
    commands.add_parser("summarize").add_argument("raw", type=Path)
    args = parser.parse_args()
    data = measure() if args.command == "measure" else summarize(json.loads(args.raw.read_text()))
    print(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
