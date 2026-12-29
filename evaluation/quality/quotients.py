"""Independent pointwise arithmetic oracle for integer division and remainder."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from math import floor, trunc
from pathlib import Path
from time import perf_counter_ns

_TYPES = {
    "java": {"int": 32, "long": 64},
    "go": {**{f"int{n}": n for n in (8, 16, 32, 64)}, **{f"uint{n}": 0 for n in (8, 16, 32, 64)}},
    "rust": {**{f"i{n}": n for n in (8, 16, 32, 64, 128)}, **{f"u{n}": 0 for n in (8, 16, 32, 64, 128)}},
    "python": {"int": None},
}
_FILES = {"java": "T.java", "go": "f.go", "rust": "f.rs", "python": "f.py"}


def _number(n):
    return n if abs(n) < 2**53 else str(n)


def _set(values):
    runs = []
    for n in sorted(set(values)):
        if runs and runs[-1][1] + 1 == n:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return dict(intervals=[dict(lower=_number(a), upper=_number(b)) for a, b in runs])


def _fraction(flags):
    flags = list(flags)
    return "all" if all(flags) else "some" if any(flags) else "none"


def _oracle(lang, typ, op, dividends, divisors):
    """Visit the entire small Cartesian product using exact rational numbers."""
    bits = _TYPES[lang][typ]
    minimum = -(2 ** (bits - 1)) if bits else None
    pairs = list(product(dividends, divisors))
    zero = _fraction(b == 0 for _, b in pairs)
    overflow = _fraction(a == minimum and b == -1 for a, b in pairs)
    behavior = dict(zeroDivisor={"java": "ArithmeticException", "python": "ZeroDivisionError"}.get(lang, "panic"),
                    quotientOverflow=("notApplicable" if not bits else "panic" if lang == "rust" else "wrap"))
    numbers = dict(dividend=_set(dividends), divisor=_set(divisors))
    answer = dict(operator=op, type=typ, rounding="floor" if lang == "python" else "towardZero",
                  remainderSign="divisor" if lang == "python" else "dividend",
                  zeroDivisor=zero, quotientOverflow=overflow, behavior=behavior, numbers=numbers,
                  fractional="unknown", complete=False)
    if zero != "none" or lang == "rust" and overflow != "none":
        return answer
    rational = [Fraction(a, b) for a, b in pairs]
    integers = [floor(q) if lang == "python" else trunc(q) for q in rational]
    remainders = [a - q * b for (a, b), q in zip(pairs, integers, strict=True)]
    numbers.update(quotient=_set(minimum if bits and q == -minimum else q for q in integers),
                   remainder=_set(remainders))
    answer.update(fractional=_fraction(q.denominator != 1 for q in rational), complete=True)
    return answer


def _row(lang, group, source, expr, expected=None):
    offset = source.encode().rindex(expr.encode())
    query = [_FILES[lang], source, offset, offset + len(expr.encode())]
    return dict(language=lang, group=group, query=query, expected=expected)


def _local(lang, typ, op, a, b, group="local"):
    expr = f"x {op} y"
    if lang == "java":
        suffix = "L" if typ == "long" else ""
        init = f"{typ} x = {a}{suffix}; {typ} y = {b}{suffix};"
        source = f"class T {{ {typ} f() {{ {init} return {expr}; }} }}"
    elif lang == "go":
        init = f"var x {typ} = {a}; var y {typ} = {b};"
        source = f"package p\nfunc f() {typ} {{ {init} return {expr} }}"
    elif lang == "rust":
        if group == "boundary":
            # Runtime parameters avoid treating compiler lints as observations.
            source = f"fn f(y: {typ}) -> {typ} {{ if y != {b} {{ return 0; }} let x: {typ} = {a}; {expr} }}"
        else:
            source = f"fn f() -> {typ} {{ let x: {typ} = {a}; let y: {typ} = {b}; {expr} }}"
    else:
        source = f"def f():\n    x = {a}\n    y = {b}\n    return {expr}\n"
    return _row(lang, group, source, expr, _oracle(lang, typ, op, [a], [b]))


def _guard(lang, op, a, b, c, d):
    expr = f"x {op} y"
    if lang == "java":
        typ = "int"
        init = f"if (x < {a} || x > {b}) return 0; if (y < {c} || y > {d}) return 0;"
        source = f"class T {{ int f(int x, int y) {{ {init} return {expr}; }} }}"
    else:
        typ = "i32"
        init = f"if x < {a} || x > {b} {{ return 0; }} if y < {c} || y > {d} {{ return 0; }}"
        source = f"fn f(x: i32, y: i32) -> i32 {{ {init} {expr} }}"
    return _row(lang, "guard", source, expr, _oracle(lang, typ, op, range(a, b + 1), range(c, d + 1)))


def cases():
    for lang, types in _TYPES.items():
        for typ, bits in types.items():
            for op in ("//" if lang == "python" else "/", "%"):
                for a, b in product((-7, -6, -1, 0, 1, 6, 7), (-3, -2, 2, 3)):
                    if bits == 0 and min(a, b) < 0:
                        continue
                    yield _local(lang, typ, op, a, b)
                if lang != "rust" or typ == "i32":
                    yield _local(lang, typ, op, 7, 0, "boundary")
                    if bits:
                        yield _local(lang, typ, op, -(2 ** (bits - 1)), -1, "boundary")

    for lang, op, span, divisors in product(("java", "rust"), ("/", "%"),
                                            ((-13, -6), (-5, 5), (6, 14), (11, 12)),
                                            ((-4, -2), (2, 3), (7, 9), (0, 2))):
        yield _guard(lang, op, *span, *divisors)
    for op, (a, b), (c, d) in product(("/", "%"), ((-7, 7), (0, 12), (-2**31, 6)),
                                      ((-1, 3), (0, 2), (3, 5))):
        expr = f"x {op} y"
        init = f"int x = p ? {a} : {b}; int y = q ? {c} : {d};"
        source = f"class T {{ int f(boolean p, boolean q) {{ {init} return {expr}; }} }}"
        yield _row("java", "choice", source, expr, _oracle("java", "int", op, [a, b], [c, d]))

    for lang, source, expr in (
        ("java", "class T { double f() { return 7.0 / 3; } }", "7.0 / 3"),
        ("java", "class T { int f(Integer a) { return a % 3; } }", "a % 3"),
        ("java", "class T { int f(int a) { return a * 2; } }", "a * 2"),
        ("go", "package p\nfunc f(x int) int { return x / 2 }", "x / 2"),
        ("go", "package p\ntype int8 = int32\nfunc f(x int8) int8 { return x % 3 }", "x % 3"),
        ("go", "package p\nfunc f(x float64) float64 { return x / 2 }", "x / 2"),
        ("rust", "fn f(x: usize) -> usize { x / 2 }", "x / 2"),
        ("rust", "type i8 = i32; fn f(x: i8) -> i8 { x % 3 }", "x % 3"),
        ("rust", "fn f(x: f32) -> f32 { x / 2.0 }", "x / 2.0"),
        ("python", "def f():\n    return 7 / 3\n", "7 / 3"),
        ("python", "def f(n: int):\n    return n // 3\n", "n // 3"),
        ("python", "def f():\n    return '%s' % 3\n", "'%s' % 3"),
    ):
        yield _row(lang, "control", source, expr)



def _digest(rows):
    return sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _old(view, file, start, end):
    result = view.at(file, start, end, facts="state,value,constraints")
    if result.get("byteOffset") != dict(start=start, end=end):
        raise ValueError("missing original expression")
    facts = result["facts"]
    for key in ("state", "value"):
        row = facts[key]
        if row["complete"] and row["kind"] == "integer":
            return _set([row["value"]])
        if row["complete"] and row.get("elementKind") == "integer":
            return _set(row["value"])
    row = facts["constraints"]
    bounds = row.get("interval", {})
    if row["complete"] and all(bounds.get(k) is not None for k in ("lower", "upper")):
        return dict(intervals=[{k: _number(v) for k, v in bounds.items()}])
    return None


def _measure(mode, queries):
    from jstring import Inspector
    if mode == "quotients":
        from jstring.dataflow import DataFlow
        from jstring.quotients import describe
        from jstring.structure import enclosing
        from jstring.typed_calls import TypedCalls

    answers = []
    cold = warm = 0
    for file, source, start, end in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        node = view.evaluator.exact_node(file, start, end)
        if node is None or node.byte_range != (start, end) or view.evaluator.root_of(file).has_error:
            raise ValueError("invalid source or selection")
        if mode == "baseline":
            answer = _old(view, file, start, end)
            t1 = perf_counter_ns()
            repeat = _old(view, file, start, end)
        else:
            resolver = TypedCalls(view.evaluator, unit_for=view._unit)
            flow = DataFlow(view.evaluator, resolver, view._unit)
            unit = view._unit(enclosing(node), view.evaluator.language_of(file))
            answer = describe(flow, file, node, unit)
            t1 = perf_counter_ns()
            repeat = describe(flow, file, node, unit)
        t2 = perf_counter_ns()
        cold += t1 - t0
        warm += t2 - t1
        if answer != repeat:
            raise ValueError("unstable answer")
        if mode == "quotients":
            if answer["complete"] == bool(answer["reasons"]):
                raise ValueError("inconsistent reasons")
            if not answer["complete"] and answer["zeroDivisor"] == answer["quotientOverflow"] == "unknown":
                if answer["fractional"] != "unknown" or "quotient" in answer.get("numbers", {}):
                    raise ValueError("unsupported answer has numeric conclusions")
                answer = None
            else:
                if not answer["evidence"]:
                    raise ValueError("missing evidence")
                answer = {k: v for k, v in answer.items() if k not in {"reasons", "evidence"}}
        answers.append(answer)
    return answers, cold, warm


def run(mode, rows):
    queries = [r["query"] for r in rows]
    if len({_digest(q) for q in queries}) != len(queries):
        raise ValueError("duplicate input")
    answers, cold, warm = _measure(mode, queries)
    scores = {}
    for row, answer in zip(rows, answers, strict=True):
        expected = row["expected"]
        by_lang = scores.setdefault(row["language"], {})
        if expected is None:
            groups = ("control",)
        elif not expected["complete"]:
            groups = ("exception",)
        else:
            groups = ("normal", expected["fractional"], "remainder" if expected["operator"] == "%" else "quotient")
        for group in groups:
            counts = by_lang.setdefault(group, Counter())
            counts["queries"] += 1
            if answer is None:
                counts["unknown"] += 1
            elif expected is None:
                counts["answered"] += 1
            elif mode == "quotients":
                counts["correctFact" if answer == expected else "wrongFact"] += 1
                if answer["fractional"] != expected["fractional"]:
                    counts["fractionalMismatch"] += 1
            elif not expected["complete"]:
                counts["answered"] += 1
            else:
                key = "remainder" if expected["operator"] == "%" else "quotient"
                counts["correctResult" if answer == expected["numbers"][key] else "wrongResult"] += 1
    return dict(schema=1, mode=mode, inputSha256=_digest(queries), oracleSha256=_digest(rows),
                predictionSha256=_digest(answers), scores=scores, answers=answers, coldNs=cold, warmNs=warm)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("freeze", "baseline", "quotients"), required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    frozen = list(cases())
    if args.mode == "freeze":
        with args.cases.open("x", encoding="utf-8") as stream:
            json.dump(frozen, stream, sort_keys=True)
        print(_digest(frozen))
        return
    if args.out is None:
        parser.error("measurement requires --out")
    rows = json.loads(args.cases.read_text(encoding="utf-8"))
    if _digest(rows) != _digest(frozen):
        raise ValueError("oracle or input changed")
    report = run(args.mode, rows)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps(report["scores"], sort_keys=True))


if __name__ == "__main__":
    main()
