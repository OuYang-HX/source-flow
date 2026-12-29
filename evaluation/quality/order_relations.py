"""Predefined, source-only comparison of scalar and relational order proofs."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import operator
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from jstring import Inspector


_OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt,
        ">=": operator.ge, "==": operator.eq, "!=": operator.ne}
_TRIPLES = tuple(product(range(3), repeat=3))
_PARAMS = "int x, int y, int z"
_FACTS = {"baseline": "state,reachability", "relations": "relations",
          "combined": "state,reachability,relations"}


def _java(group, body, query, expected, params=_PARAMS):
    source = f"class T {{ boolean f({params}) {{ {body} }} }}"
    start = source.rindex(query)
    return group, "T.java", source, start, start + len(query), expected


def _label(outcomes):
    values = set(outcomes)
    if not values:
        return "excluded"
    if len(values) == 2:
        return "mixed"
    return "true" if values.pop() else "false"


def cases():
    """Every total preorder of three integers occurs in the 27 triples."""
    for a, left, b in product(_OPS, (True, False), _OPS):
        first, last = _OPS[a], _OPS[b]
        active = [(x, y, z) for x, y, z in _TRIPLES if first(x, y) == left]
        guard, check = f"x {a} y", f"y {b} x"
        prefix = f"if ({guard}) " if left else f"if ({guard}) return false; "
        suffix = " return false;" if left else ""
        body = prefix + f"return {check};" + suffix
        expected = _label(last(y, x) for x, y, z in active)
        yield _java("direct", body, check, expected)
        connector = "&&" if left else "||"
        expr = f"{guard} {connector} {check}"
        yield _java("operand", f"return {expr};", check, expected)
        whole = _label(last(y, x) if first(x, y) == left else not left
                       for x, y, z in _TRIPLES)
        yield _java("logical", f"return {expr};", expr, whole)
        inner = f"if ({guard})" if left else f"if (!({guard}))"
        body = f"{inner} {{ if ({check}) return x < z; }} return false;"
        result = _label(x < z for x, y, z in active if last(y, x))
        yield _java("nested", body, "x < z", result)
        for c, right in product(_OPS, (True, False)):
            second = _OPS[c]
            expr = f"y {c} z"
            second_guard = f"if ({expr}) " if right else f"if ({expr}) return false; "
            tail = " return false;" if right else ""
            query = f"x {b} z"
            body = f"{inner} {{ {second_guard}return {query};{tail} }} return false;"
            result = _label(last(x, z) for x, y, z in active if second(y, z) == right)
            yield _java("chain", body, query, result)
        for assignment, target in (("x = z", lambda x, y, z: (z, y)),
                                   ("y = x", lambda x, y, z: (x, x))):
            body = f"{inner} {{ {assignment}; return {check}; }} return false;"
            result = _label(last(t, s) for s, t in (target(*v) for v in active))
            yield _java("write", body, check, result)

    # Explicit counterexamples. Both values occur for the queried expression.
    for params, prefix, query in (
        (_PARAMS, "", "x + 1 > x"),
        ("long x", "", "x - 1 < x"),
        (_PARAMS, "if (x >= y) return false; y++;", "x < y"),
        (_PARAMS, "if (x >= y) return false; x += z;", "x < y"),
        (_PARAMS, "if (x >= y) return false; if (z == 0) x = y;", "x < y"),
        (_PARAMS, "if (x >= y) return false; while (z > 0) { x = y; z--; }", "x < y"),
        ("double x, double y", "if (x < y) return false;", "y <= x"),
        ("Integer x, Integer y", "if (x != y) return false;", "x < 0"),
        ("int[] a, int[] b, int y", "if (a[0] >= y) return false; b[0] = y;", "a[0] < y"),
    ):
        yield _java("counterexample", f"{prefix} return {query};", query, "mixed", params)
    # Python's rich comparisons can be overloaded, even for annotated inputs.
    source = "def f(x: int, y: int):\n    if x < y:\n        return y <= x\n    return False\n"
    start = source.index("y <= x")
    yield "counterexample", "t.py", source, start, start + len("y <= x"), "mixed"


def _digest(rows):
    return sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def _answer(facts):
    values = set()
    for name, fact in facts.items():
        if not fact["complete"]:
            continue
        if name in {"relations", "reachability"} and fact.get("mayReach") is False:
            values.add("excluded")
        elif type(fact.get("value")) is bool:
            values.add("true" if fact["value"] else "false")
    return values.pop() if len(values) == 1 else "conflict" if values else "unknown"


def _measure(mode, queries):
    cold, warm = 0, 0
    predictions = []
    for file, source, start, end in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        first = view.at(file, start, end, facts=_FACTS[mode])
        t1 = perf_counter_ns()
        again = view.at(file, start, end, facts=_FACTS[mode])
        t2 = perf_counter_ns()
        if first != again or first.get("byteOffset") != {"start": start, "end": end}:
            raise ValueError("unstable result or invalid selection")
        cold += t1 - t0
        warm += t2 - t1
        predictions.append(_answer(first["facts"]))
    return predictions, cold, warm


def run(mode):
    rows = list(cases())
    queries = [row[1:-1] for row in rows]
    trials = [_measure(mode, queries) for _ in range(3)]
    answers = trials[0][0]
    if any(out != answers for out, _, _ in trials):
        raise ValueError("prediction changed across runs")
    scores = {}
    for (group, *_, expected), answer in zip(rows, answers, strict=True):
        result = "correct" if expected == answer else "unknown" if answer == "unknown" else "incorrect"
        for key in (group, "all"):
            counter = scores.setdefault(key, Counter())
            counter["queries"] += 1
            counter[expected] += 1
            counter[result] += 1
            counter[f"{expected}/{answer}"] += 1
    return dict(schema=1, mode=mode, inputSha256=_digest(queries), oracleSha256=_digest(rows),
                predictionSha256=_digest(answers), scores=scores, answers=answers,
                coldNs=median(t[1] for t in trials), warmNs=median(t[2] for t in trials))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=_FACTS, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    report = run(args.mode)
    args.out.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["scores"]["all"], sort_keys=True))


if __name__ == "__main__":
    main()
