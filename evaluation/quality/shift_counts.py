"""Frozen arithmetic examples for source-level integer shift counts."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns

_WEB = {"javascript": "js", "typescript": "ts", "tsx": "tsx", "arkts": "ets"}
_OPS = ("<<", ">>", ">>>")
_FIXED = {
    "java": {"byte": 32, "short": 32, "char": 32, "int": 32, "long": 64},
    "rust": {f"{p}{n}": n for p in ("i", "u") for n in (8, 16, 32, 64, 128)},
    "go": {**{f"{p}{n}": n for p in ("int", "uint") for n in (8, 16, 32, 64)},
           "byte": 8, "rune": 32},
}
_FILES = {"java": "T.java", "rust": "f.rs", "go": "f.go", "python": "f.py",
          "c": "f.c", "cpp": "f.cpp", **{lang: f"f.{ext}" for lang, ext in _WEB.items()}}
_BEHAVIOR = {"rust": ("overflow", "overflow"), "go": ("panic", "defined"),
             "python": ("ValueError", "unbounded")}
_FIELDS = ("operator", "operand", "count", "negative", "atLeastWidth", "outside", "behavior", "effectiveCount")


def _set(values, interval=False):
    numbers = sorted(set(values))
    if not interval:
        return {"values": numbers}
    spans = []
    for n in numbers:
        if spans and spans[-1]["upper"] == n - 1:
            spans[-1]["upper"] = n
        else:
            spans.append(dict(lower=n, upper=n))
    return {"intervals": spans}


def _fraction(flags):
    flags = list(flags)
    return "all" if all(flags) else "some" if any(flags) else "none"


def _expect(lang, op, typ, bits, values, interval):
    """Enumerate each count, including every interior point of a guard."""
    negative, wide = _BEHAVIOR.get(lang, ("mask", "mask"))
    if lang == "java":
        typ = "long" if typ == "long" else "int"
    flags = [(n < 0, bits is not None and n >= bits) for n in values]
    outside = _fraction(a or b for a, b in flags)
    answer = dict(operator=op, operand=dict(type=typ, bits=bits), count=_set(values, interval),
                  negative=_fraction(a for a, _ in flags), atLeastWidth=_fraction(b for _, b in flags),
                  outside=outside, behavior=dict(negative=negative, atLeastWidth=wide))
    if negative == "mask":
        answer["effectiveCount"] = _set((n & (bits - 1) for n in values), interval)
    elif outside == "none" or lang == "go" and answer["negative"] == "none":
        answer["effectiveCount"] = answer["count"]
    return answer


def _row(lang, group, source, expr, expected=None):
    start = source.encode().rindex(expr.encode())
    return dict(language=lang, group=group, query=[_FILES[lang], source, start, start + len(expr.encode())],
                expected=expected)


def _fixed(lang, typ, op, group, numbers):
    bits = _FIXED[lang][typ]
    guard = group == "guard"
    n = numbers[0]
    rhs = "k"
    body = param = ""
    if guard:
        end = numbers[-1]
        if lang == "java":
            param = ", int k"
            body = f"if (k < {n} || k > {end}) return 0; "
        else:
            param = ", k: i32" if lang == "rust" else ", k int"
            terminator = "" if lang == "rust" else ";"
            body = f"if k < {n} || k > {end} {{ return 0; }}{terminator} "
    elif group == "choice":
        param = ", boolean b"
        body = f"int k = b ? {n} : {numbers[1]}; "
    elif group == "literal":
        rhs = str(n) + ("L" if lang == "java" and n >= 2**31 else "")
    elif lang == "go":
        body = f"k := {n}; "
    elif lang == "rust":
        body = f"let k: i32 = {n}; "
    else:
        body = f"long k = {n}L; "
    expr = f"x {op} {rhs}"
    if lang == "java":
        source = f"class T {{ long f({typ} x{param}) {{ {body}return {expr}; }} }}"
    elif lang == "rust":
        source = f"fn f(x: {typ}{param}) -> {typ} {{ {body}{expr} }}"
    else:
        source = f"package p\nfunc f(x {typ}{param}) {typ} {{ {body}return {expr} }}"
    return _row(lang, group, source, expr, _expect(lang, op, typ, bits, numbers, guard))


def _dynamic(lang, op, n, local):
    expr = f"x {op} k" if local else f"3 {op} {n}"
    if lang == "python":
        typ, bits = "int", None
        body = f"    x = 3\n    k = {n}\n" if local else ""
        source = f"def f():\n{body}    return {expr}\n"
    else:
        typ, bits = "number", 32
        hint = "" if lang == "javascript" else ": number"
        body = f"const x{hint} = 3; const k{hint} = {n}; " if local else ""
        source = f"function f(){hint} {{ {body}return {expr}; }}"
    return _row(lang, "local" if local else "literal", source, expr,
                _expect(lang, op, typ, bits, [n], False))


def cases():
    for lang, types in _FIXED.items():
        for typ, bits in types.items():
            for op in _OPS if lang == "java" else _OPS[:2]:
                # For Rust use only in-range constants. Exercise overflow
                # through runtime parameters, independently of compiler lints.
                for n in (-1, 0, bits - 1, bits, bits + 1, bits * 2):
                    if lang == "rust" and not 0 <= n < bits:
                        continue
                    if lang != "go" or n >= 0:
                        yield _fixed(lang, typ, op, "literal", [n])
                    yield _fixed(lang, typ, op, "local", [n])
                for a, b in ((-3, -1), (-1, 1), (0, bits - 1),
                             (bits - 1, bits + 1), (bits, bits + 2), (-1, bits + 1)):
                    yield _fixed(lang, typ, op, "guard", range(a, b + 1))
                if lang == "java":
                    yield _fixed(lang, typ, op, "literal", [2**36 + 3])
                    for pair in ((-1, bits), (0, bits), (2, bits - 1)):
                        yield _fixed(lang, typ, op, "choice", pair)
    for lang in (*_WEB, "python"):
        ops = _OPS[:2] if lang == "python" else _OPS
        for op, n, local in product(ops, (-33, -1, 0, 1, 31, 32, 33, 64, 2**32 + 5), (False, True)):
            yield _dynamic(lang, op, n, local)
    for lang in _WEB:
        hint = "" if lang == "javascript" else ": number"
        for arg, expr in (("x" + hint, "x >> 3"), ("k" + hint, "2 << k"), ("", "1 >> 1.5")):
            yield _row(lang, "control", f"function f({arg}){hint} {{ return {expr}; }}", expr)
        if lang != "arkts":
            yield _row(lang, "control", "function f() { return 2n << -1n; }", "2n << -1n")
    for lang, source, expr in (
        ("java", "class T { int f(Integer x) { return x >> 31; } }", "x >> 31"),
        ("java", "class T { int f(int x) { return x + 32; } }", "x + 32"),
        ("java", "class T { int f(int x, int[] a) { return x << a[0]; } }", "x << a[0]"),
        ("go", "package p\nfunc f(x int) int { return x << 32 }", "x << 32"),
        ("go", "package p\ntype uint8 = uint64\nfunc f(x uint8) uint8 { return x >> 8 }", "x >> 8"),
        ("go", "package p\nfunc f(x uint32, k func() uint32) uint32 { return x << k() }", "x << k()"),
        ("rust", "fn f(x: usize) -> usize { x << 32 }", "x << 32"),
        ("rust", "type u8 = u32; fn f(x: u8) -> u8 { x >> 8 }", "x >> 8"),
        ("rust", "fn f(x: u32, k: fn() -> u32) -> u32 { x << k() }", "x << k()"),
        ("python", "def f(x: int):\n    return x << 32\n", "x << 32"),
        ("python", "def f(k):\n    return 1 >> k\n", "1 >> k"),
        ("python", "def f():\n    return 2 << 1.5\n", "2 << 1.5"),
        ("c", "int f(int x) { return x >> 32; }", "x >> 32"),
        ("cpp", "long f(long x) { return x << 32; }", "x << 32"),
    ):
        yield _row(lang, "control", source, expr)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _previous(view, file, node):
    right = node.child_by_field_name("right")
    result = view.at(file, *right.byte_range, facts="value,state,constraints")
    if result.get("byteOffset") != dict(start=right.start_byte, end=right.end_byte):
        raise ValueError("missing original count")
    facts = result["facts"]
    for key in ("state", "value"):
        row = facts[key]
        if row["complete"]:
            if row["kind"] == "integer":
                return dict(count=_set([row["value"]]))
            if row.get("elementKind") == "integer":
                return dict(count=_set(row["value"]))
    row = facts["constraints"]
    if row["complete"] and all(row.get("interval", {}).get(k) is not None for k in ("lower", "upper")):
        return dict(count=dict(intervals=[row["interval"]]))
    return None


def _measure(mode, queries):
    from jstring import Inspector
    if mode == "shifts":
        from jstring.dataflow import DataFlow
        from jstring.shifts import describe
        from jstring.structure import enclosing
        from jstring.typed_calls import TypedCalls

    answers, cold, warm = [], 0, 0
    for file, source, start, end in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        node = view.evaluator.exact_node(file, start, end)
        if not node or node.byte_range != (start, end) or view.evaluator.root_of(file).has_error:
            raise ValueError("invalid source or selection")
        if mode == "baseline":
            answer = _previous(view, file, node)
            t1 = perf_counter_ns()
            repeat = _previous(view, file, node)
        else:
            # Query the analysis itself. No label or case metadata enters it.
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
        if mode == "shifts":
            if answer["complete"]:
                if not answer["evidence"] or answer["reasons"]:
                    raise ValueError("missing source evidence")
                answer = {k: answer[k] for k in _FIELDS if k in answer}
            else:
                if not answer["reasons"] or any(answer[k] != "unknown"
                                                for k in ("negative", "atLeastWidth", "outside")):
                    raise ValueError("unexplained incomplete answer")
                answer = None
        answers.append(answer)
    return answers, cold, warm


def run(mode, rows):
    queries = [r["query"] for r in rows]
    if len({_digest(q) for q in queries}) != len(rows):
        raise ValueError("duplicate query")
    answers, cold, warm = _measure(mode, queries)
    scores = {}
    for row, answer in zip(rows, answers, strict=True):
        expected = row["expected"]
        language = scores.setdefault(row["language"], {})
        if expected is None:
            group = language.setdefault("control", Counter())
            group["queries"] += 1
            group["unknown" if answer is None else "answered"] += 1
            continue
        for key in ("grid", row["group"], expected["outside"]):
            group = language.setdefault(key, Counter())
            group["queries"] += 1
            if answer is None:
                group["unknown"] += 1
            else:
                group["correctCount" if answer["count"] == expected["count"] else "wrongCount"] += 1
                if mode == "shifts":
                    group["correctFact" if answer == expected else "wrongFact"] += 1
                    if answer["outside"] != expected["outside"]:
                        group["outsideMismatch"] += 1
    return dict(schema=1, mode=mode, inputSha256=_digest(queries), oracleSha256=_digest(rows),
                predictionSha256=_digest(answers), scores=scores, answers=answers, coldNs=cold, warmNs=warm)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=("freeze", "baseline", "shifts"), required=True)
    cli.add_argument("--cases", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    frozen = list(cases())
    if args.mode == "freeze":
        with args.cases.open("x", encoding="utf-8") as stream:
            json.dump(frozen, stream, sort_keys=True)
        print(_digest(frozen))
        return
    if args.out is None:
        cli.error("measurement requires --out")
    rows = json.loads(args.cases.read_text(encoding="utf-8"))
    if _digest(rows) != _digest(frozen):
        raise ValueError("frozen input changed")
    report = run(args.mode, rows)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps(report["scores"], sort_keys=True))


if __name__ == "__main__":
    main()
