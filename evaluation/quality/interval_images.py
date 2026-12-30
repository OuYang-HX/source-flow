"""Blind registration and replay for signed integer interval images.

Only the explicit replay command imports a candidate. The independent
oracle and mock tests use the Python standard library and inert integers.
"""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import combinations_with_replacement, product
import json
from pathlib import Path
from time import process_time_ns


_BASE = ("&", "|", "^", "/", "%")
_SHIFTS = ("<<", ">>", ">>>")
_BUDGET = 32768
_SMALL = (0, 32, 256, 4096)
_LOCK = {"java": "58758ae56dd8426368c3b258f7acf0e6a3c12257418f2840910e64a58badac2d", "toy": "5e9d0fe815611291b5de036c9a8194868bc03c782937d83a572700ad3017e797"}


def _encode(row):
    return (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _signed(value, bits):
    half = 2 ** (bits - 1)
    return (value + half) % (2 * half) - half


@lru_cache(maxsize=4096)
def _point(op, a, b, bits):
    """Independent scalar specification. None denotes abnormal division."""
    modulus = 2 ** bits
    if op in ("&", "|", "^"):
        # Index the truth table by two unsigned binary digits, high bit first.
        table = {"&": "0001", "|": "0111", "^": "0110"}[op]
        left = format(a % modulus, f"0{bits}b")
        right = format(b % modulus, f"0{bits}b")
        digits = "".join(table[2 * int(x) + int(y)] for x, y in zip(left, right, strict=True))
        return _signed(int(digits, 2), bits)
    if op in ("/", "%"):
        if b == 0:
            return None
        quotient, remainder = divmod(abs(a), abs(b))
        if op == "%":
            return -remainder if a < 0 else remainder
        return _signed(-quotient if (a < 0) != (b < 0) else quotient, bits)
    if op not in _SHIFTS or bits not in (32, 64):
        raise ValueError("unsupported reference operation")
    factor = 2 ** (b % bits)
    if op == "<<":
        return _signed(a * factor, bits)
    if op == ">>":
        return a // factor
    # A zero distance preserves the sign of the original bit pattern.
    return _signed((a % modulus) // factor, bits)


def _short(bits, op):
    mid = 2 ** (bits - 2)
    low, high = -2 * mid, 2 * mid - 1
    left = ((low, low), (low, low + 4), (-mid - 2, -mid + 2), (-33, -27), (-8, -3),
            (-3, 2), (-1, -1), (0, 0), (1, 8), (13, 17), (mid - 1, mid + 2),
            (high - 4, high), (high, high))
    if op in _BASE:
        right = ((low, low + 1), (-mid - 1, -mid + 1), (-9, -5), (-3, -1), (-1, -1),
                 (-2, 2), (0, 0), (0, 1), (1, 1), (1, 4), (7, 10), (mid - 2, mid + 2),
                 (high - 1, high))
    else:
        right = ((low, low + 2), (-bits - 1, -bits + 1), (-bits, -bits), (-4, -1), (-1, 2),
                 (0, 0), (1, 3), (bits - 1, bits - 1), (bits - 2, bits + 2), (bits, bits),
                 (2 * bits - 2, 2 * bits + 1), (high - 2, high), (31, 32), (63, 64))
    yield from product(left, right)
    yield (low, low + 1), (-2, -1)
    yield (low + 1, low + 1), (-1, -1)
    yield (high - 8, high), (-4, 0)
    yield (-14, -9), (-9, -4)
    yield (-10, -2), (2, 10)
    yield (2, 10), (1, 9)
    # A diagonal sweep through ordinary small classroom numbers. The inputs
    # of each individual query are still independent closed intervals.
    for i in range(27):
        a, b = i - 13, (i * 7) % 23 - 11
        yield (a, a + i % 5), (b, b + i % 3)


def _proofs(bits):
    """Written bounds plus two attaining operand pairs, no range enumeration."""
    mid = 2 ** (bits - 2)
    lo, hi = -2 * mid, 2 * mid - 1
    full, pos, negative = (lo, hi), (0, hi), (lo, -1)
    zero, one, ones = (0, 0), (1, 1), (-1, -1)
    yield "&", full, zero, zero, zero, zero, "zero-mask"
    yield "&", full, ones, full, (lo, -1), (hi, -1), "identity"
    yield "&", full, pos, pos, zero, (hi, hi), "clear-sign"
    yield "&", full, (37, 37), (0, 37), (0, 37), (37, 37), "submask"
    yield "|", full, zero, full, (lo, 0), (hi, 0), "identity"
    yield "|", full, ones, ones, (0, -1), (0, -1), "all-bits"
    yield "|", negative, pos, negative, (lo, 0), (-1, 0), "set-sign"
    yield "^", full, zero, full, (lo, 0), (hi, 0), "identity"
    yield "^", full, ones, full, (hi, -1), (lo, -1), "complement"
    yield "^", negative, negative, pos, (lo, lo), (lo, -1), "equal-sign"
    yield "^", negative, pos, negative, (lo, 0), (-1, 0), "opposite-sign"
    for op in ("/", "%"):
        yield op, full, zero, None, None, None, "zero-divisor"
    yield "/", full, one, full, (lo, 1), (hi, 1), "identity"
    yield "/", full, ones, full, (lo, -1), (lo + 1, -1), "negative-overflow"
    yield "/", full, (-1, 1), full, (lo, 1), (hi, 1), "contains-one"
    yield "/", full, (2, 2), (-mid, mid - 1), (lo, 2), (hi, 2), "halve"
    yield "%", full, (-1, 1), zero, (lo, -1), (hi, 1), "unit-remainder"
    yield "%", full, (lo, lo), (-hi, hi), (-hi, lo), (hi, lo), "proper-remainder"
    yield "%", full, (-hi, hi), (1 - hi, hi - 1), (1 - hi, hi), (hi - 1, hi), "proper-remainder"
    yield "%", pos, (0, 17), (0, 16), (0, 17), (16, 17), "positive-remainder"
    shifts = (1, bits - 1)
    last = (bits - 1, bits - 1)
    for op in _SHIFTS:
        yield op, full, full, full, (lo, 0), (hi, 0), "contains-zero-distance"
        yield op, full, (bits, bits), full, (lo, bits), (hi, bits), "masked-zero-distance"
    yield "<<", full, shifts, (lo, hi - 1), (-mid, 1), (mid - 1, 1), "even-left"
    yield "<<", full, last, (lo, 0), (1, bits - 1), (0, bits - 1), "parity"
    yield ">>", full, shifts, (-mid, mid - 1), (lo, 1), (hi, 1), "signed-shrinks"
    yield ">>", full, last, (-1, 0), (-1, bits - 1), (0, bits - 1), "sign-only"
    yield ">>>", full, shifts, pos, (0, 1), (-1, 1), "zero-sign"
    yield ">>>", full, last, (0, 1), (0, bits - 1), (-1, bits - 1), "one-bit"


def _wide(bits):
    hi = 2 ** (bits - 1) - 1
    lo = -hi - 1
    yield (lo + 11, -2), (lo + 7, -3)
    yield (lo + 3, -1), (-128, 135)
    yield (lo // 2, hi // 2), (0, hi - 3)
    yield (17, hi - 4), (-hi + 3, hi - 1)
    yield (lo + 5, hi - 1), (-bits - 1, bits - 1)


def _probes(interval, bits):
    a, b = interval
    points = {a, a + 1, b - 1, b, (a + b) // 2, (3 * a + b) // 4, (a + 3 * b) // 4}
    for center in (-bits, -1, 0, 1, bits):
        points.update((center - 1, center, center + 1))
    return sorted(x for x in points if a <= x <= b)


def _sample(op, bits, left, right, probe):
    if probe:
        axes = [_probes(xs, bits) for xs in (left, right)]
    else:
        axes = [range(a, b + 1) for a, b in (left, right)]
        if len(axes[0]) * len(axes[1]) > 256:
            raise ValueError("short reference limit")
    values, lower, upper, checked = set(), None, None, 0
    for x, y in product(*axes):
        value = _point(op, x, y, bits)
        checked += 1
        if value is None:
            continue
        values.add(value)
        if lower is None or value < lower[2]:
            lower = (x, y, value)
        if upper is None or value > upper[2]:
            upper = (x, y, value)
    if not values:
        if probe:
            raise ValueError("no normal witness in probe")
        return dict(kind="empty", bounds=None, witnesses=[], checked=checked, distinct=0)
    return dict(kind="probe" if probe else "exact", bounds=(lower[2], upper[2]),
                witnesses=[lower, upper], checked=checked, distinct=len(values))


def _row(group, bits, op, left, right, proof=None):
    query = dict(group=group, bits=bits, op=op, left=left, right=right)
    if proof is None:
        label = _sample(op, bits, left, right, group == "probe")
    else:
        bounds, p, q, rule = proof
        witnesses = []
        if bounds is not None:
            for (x, y), value in zip((p, q), bounds, strict=True):
                if not (left[0] <= x <= left[1] and right[0] <= y <= right[1]
                        and _point(op, x, y, bits) == value):
                    raise ValueError("invalid attaining pair")
                witnesses.append((x, y, value))
        label = dict(kind="exact" if bounds else "empty", bounds=bounds, witnesses=witnesses, rule=rule)
    rows = left[1] - left[0] + 1
    exceptional = rows if op in ("/", "%") and right[0] <= 0 <= right[1] else 0
    normal = rows * (right[1] - right[0] + 1) - exceptional
    if (normal == 0) != (label["kind"] == "empty"):
        raise ValueError("wrong normal domain")
    return dict(query=query, label=dict(label, exceptional=exceptional, normal=normal))


def _rows(suite):
    if suite == "toy":
        intervals = list(combinations_with_replacement(range(-8, 8), 2))
        for op in _BASE:
            for a, b in product(intervals, repeat=2):
                yield _row("toy", 4, op, a, b)
        return
    if suite != "java":
        raise ValueError("unknown suite")
    for bits in (32, 64):
        for op in _BASE + _SHIFTS:
            for a, b in _short(bits, op):
                yield _row("short", bits, op, a, b)
            for a, b in _wide(bits):
                yield _row("probe", bits, op, a, b)
        for op, a, b, *proof in _proofs(bits):
            yield _row("proof", bits, op, a, b, proof)


def _register(suite, output):
    digest, inputs, labels = sha256(), sha256(), sha256()
    groups, kinds, ops, classes = Counter(), Counter(), Counter(), Counter()
    seen = set()
    for row in _rows(suite):
        q, label = row["query"], row["label"]
        # Toy generation is the direct product of two duplicate-free
        # enumerations. Check overlaps between named Java strata here.
        if suite == "java":
            key = q["bits"], q["op"], q["left"], q["right"]
            if key in seen:
                raise ValueError(f"duplicate interval pair {key}")
            seen.add(key)
        groups[q["group"]] += 1
        kinds[label["kind"]] += 1
        ops[q["op"]] += 1
        if label["exceptional"] and label["normal"]:
            classes["mixedZero"] += 1
        if q["group"] in ("short", "toy"):
            classes["enumeratedPairs"] += label["checked"]
        if q["group"] == "probe":
            classes["sampledPairs"] += label["checked"]
        encoded = _encode(row)
        output.write(encoded)
        digest.update(encoded)
        inputs.update(_encode(q))
        labels.update(_encode(label))
    return dict(suite=suite, rows=sum(groups.values()), ledger=digest.hexdigest(),
                inputs=inputs.hexdigest(), labels=labels.hexdigest(), groups=dict(groups),
                kinds=dict(kinds), operations=dict(ops), **classes)


class _Budget:
    def __init__(self, limit):
        self.limit = limit
        self.calls = self.spent = self.requested = 0
        self.denied = self.invalid = False

    def spend(self, n=1):
        self.calls += 1
        if type(n) is not int or n < 0:
            self.invalid = True
            raise ValueError("invalid work charge")
        self.requested += n
        if self.denied or self.spent + n > self.limit:
            self.denied = True
            raise ValueError("work budget exceeded")
        self.spent += n


def _classify(label, answer, bits):
    if type(answer) is not tuple or len(answer) != 2 or any(type(v) is not int for v in answer):
        return dict(outcome="malformed")
    a, b = answer
    missed = [w for w in label["witnesses"] if not a <= w[2] <= b]
    result = dict(answer=answer, missed=missed)
    if not -(2 ** (bits - 1)) <= a <= b < 2 ** (bits - 1):
        return dict(result, outcome="malformed")
    if label["kind"] == "empty":
        return dict(result, outcome="answeredEmpty")
    if missed:
        return dict(result, outcome="omitted")
    if label["kind"] == "probe":
        return dict(result, outcome="noCounterexample")
    low, high = label["bounds"]
    extra = (low - a, b - high)
    return dict(result, outcome="loose" if any(extra) else "tight", extra=extra)


def _grade(image, row, limit=_BUDGET):
    """Pass only operands, width and budget. Keep scoring out of the timer."""
    q, label = row["query"], row["label"]
    args = q["op"], *q["left"], *q["right"], q["bits"]
    budget = _Budget(limit)
    start = process_time_ns()
    try:
        answer = image(*args, budget)
    except ValueError:
        elapsed = process_time_ns() - start
        outcome = "budget" if budget.denied else "refusedEmpty" if label["kind"] == "empty" else "unknown"
        result = dict(outcome=outcome)
    except Exception as exc:
        elapsed = process_time_ns() - start
        result = dict(outcome="exception", exception=type(exc).__name__)
    else:
        elapsed = process_time_ns() - start
        result = _classify(label, answer, q["bits"])
        if budget.denied:
            result["outcome"] = "ignoredBudget"
    if budget.invalid:
        result["outcome"] = "invalidCharge"
    return dict(result, limit=limit, calls=budget.calls, spent=budget.spent,
                requested=budget.requested, denied=budget.denied), elapsed


def _stats(values):
    if not values:
        return {}
    ordered = sorted(values)
    n = len(ordered)
    return dict(n=n, total=sum(ordered), median=ordered[(n - 1) // 2],
                p95=ordered[(95 * n + 99) // 100 - 1], maximum=ordered[-1])


def _run(image, rows, output, times, limits):
    counts, by_cell, by_kind, extras, elapsed, spent, calls = Counter(), {}, {}, [], [], [], []
    omitted = no_charges = exhausted = 0
    content = sha256()
    for index, row in rows:
        q = row["query"]
        for limit in limits:
            result, ns = _grade(image, row, limit)
            key = f"{limit}:{q['bits']}:{q['op']}:{q['group']}"
            counts[result["outcome"]] += 1
            by_cell.setdefault(key, Counter())[result["outcome"]] += 1
            by_kind.setdefault(row["label"]["kind"], Counter())[result["outcome"]] += 1
            if result["outcome"] == "loose":
                extras.append(sum(result["extra"]))
            omitted += bool(result.get("missed"))
            no_charges += not result["calls"]
            exhausted += result["denied"]
            encoded = _encode(dict(index=index, **result))
            output.write(encoded)
            content.update(encoded)
            times.write(_encode(dict(index=index, limit=limit, ns=ns)))
            elapsed.append(ns)
            spent.append(result["spent"])
            calls.append(result["calls"])
    report = dict(answers=content.hexdigest(), rows=sum(counts.values()), outcomes=counts, byCell=by_cell,
                  byKind=by_kind, rowsMissingWitness=omitted, looseExtraWidth=_stats(extras),
                  denied=exhausted, noChargeCalls=no_charges, spent=_stats(spent), chargeCalls=_stats(calls))
    return report, _stats(elapsed)


def _check(suite, ledger):
    digest = sha256()
    with ledger.open("rb") as data:
        for chunk in iter(lambda: data.read(65536), b""):
            digest.update(chunk)
    if digest.hexdigest() != _LOCK[suite]:
        raise ValueError("unregistered interval ledger")


def _records(path, small=False):
    with path.open("rb") as data:
        for i, raw in enumerate(data):
            row = json.loads(raw)
            if not small or row["query"]["group"] in ("proof", "probe"):
                yield i, row


def replay(suite, ledger, directory, verify=None):
    _check(suite, ledger)
    directory.mkdir(exist_ok=False)
    from jstring.inferred_constraints import _image

    batches = {"main": (_BUDGET,)}
    if suite == "java":
        batches["reduced"] = _SMALL
    reports, costs = {}, {}
    for name, limits in batches.items():
        rows = _records(ledger, small=name == "reduced")
        with (directory / f"{name}.jsonl").open("xb") as output, (directory / f"{name}.ns.jsonl").open("xb") as times:
            reports[name], costs[name] = _run(_image, rows, output, times, limits)
    raw = _encode(dict(suite=suite, ledger=_LOCK[suite], batches=reports))
    (directory / "report.json").write_bytes(raw)
    (directory / "process-ns.json").write_bytes(_encode(costs))
    for name, report in reports.items():
        print(name, {k: v for k, v in report.items() if k != "byCell"}, costs[name])
    if verify and (verify / "report.json").read_bytes() != raw:
        raise SystemExit("different classifications, charges or raw answers")
    bad = {"exception", "omitted", "malformed", "answeredEmpty", "invalidCharge", "ignoredBudget"}
    if any(bad.intersection(r["outcomes"]) for r in reports.values()):
        raise SystemExit("review recorded counterexamples or contract failures")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "replay"))
    parser.add_argument("suite", choices=("java", "toy"))
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        with args.ledger.open("xb") as output:
            summary = _register(args.suite, output)
        _check(args.suite, args.ledger)
        print(json.dumps(summary, sort_keys=True))
    elif args.out is None:
        parser.error("replay requires a fresh --out directory")
    else:
        replay(args.suite, args.ledger, args.out, args.verify)


if __name__ == "__main__":
    main()
