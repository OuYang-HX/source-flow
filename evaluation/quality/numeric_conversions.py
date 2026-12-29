"""Independent boundary grid for source-only, fixed-width integer conversions."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns

# Signed byte count. The oracle uses byte slices, not the solver's arithmetic.
_TYPES = {
    "java": {"byte": -1, "short": -2, "char": 2, "int": -4, "long": -8},
    "go": {f"{prefix}int{8 * size}": sign * size
           for prefix, sign in (("", -1), ("u", 1)) for size in (1, 2, 4, 8)},
    "rust": {f"{prefix}{8 * size}": sign * size
             for prefix, sign in (("i", -1), ("u", 1)) for size in (1, 2, 4, 8, 16)},
}


def _limits(width):
    n = 256 ** abs(width)
    return (-n // 2, n // 2 - 1) if width < 0 else (0, n - 1)


def _expected(value, width):
    data = value.to_bytes(17, "little", signed=True)
    return int.from_bytes(data[:abs(width)], "little", signed=width < 0)


def _number(n):
    return n if abs(n) < 2**53 else str(n)


def _ranges(*pairs):
    return dict(intervals=[dict(lower=_number(a), upper=_number(b)) for a, b in pairs])


def _points(points):
    return dict(values=[_number(n) for n in sorted(set(points))])


def _image(points):
    runs = []
    for value in sorted(set(points)):
        if runs and value == runs[-1][1] + 1:
            runs[-1][1] = value
        else:
            runs.append([value, value])
    return _ranges(*runs)


def _domain(name, width):
    low, high = _limits(width)
    return dict(name=name, bits=abs(width) * 8, signed=width < 0, lower=_number(low), upper=_number(high))


def _oracle(lang, src, dst, points=None, *, interval=False):
    types = _TYPES[lang]
    a, b = types[src], types[dst]
    left, right = _limits(a), _limits(b)
    if points is None:
        # A complete source domain covers every target word if it is at
        # least as wide. A narrower signed domain splits on unsigned extension.
        before = _ranges(left)
        if abs(a) >= abs(b):
            after = _ranges(right)
        elif a < 0 < b:
            after = _ranges((0, left[1]), (_expected(left[0], b), right[1]))
        else:
            after = _ranges(left)
        verdict = "all" if right[0] <= left[0] and left[1] <= right[1] else "some"
    else:
        mapped = [_expected(n, b) for n in points]
        unchanged = [x == y for x, y in zip(points, mapped, strict=True)]
        verdict = "all" if all(unchanged) else "some" if any(unchanged) else "none"
        make = _image if interval else _points
        before, after = make(points), make(mapped)
    return dict(input=before, output=after, target=_domain(dst, b), preservation=verdict)


def _source(lang, src, dst, form, value):
    param = form == "parameter"
    literal = form == "literal"
    operand = "x"
    body = ""
    if form == "expression":
        # Keep the operation representable, even at the source minimum.
        if value == _limits(_TYPES[lang][src])[0]:
            value += 1
            operand = "(x - 1)"
        else:
            value -= 1
            operand = "(x + 1)"
    if form == "copy":
        operand = "y"
    if lang == "java":
        arg = f"{src} x" if param else ""
        if not param:
            text = str(value) + ("L" if src == "long" else "")
            if literal:
                operand = f"({src}) {text}"
            else:
                body = f"{src} x = {text}; "
                if form == "copy":
                    body += f"{src} y = x; "
        expr = f"({dst}) {operand}"
        return "T.java", f"class T {{ {dst} f({arg}) {{ {body}return {expr}; }} }}", expr
    if lang == "rust":
        arg = f"x: {src}" if param else ""
        if literal:
            operand = f"({value}{src})"
        elif not param:
            body = f"let x: {src} = {value}; "
            if form == "copy":
                body += f"let y: {src} = x; "
        expr = f"{operand} as {dst}"
        return "f.rs", f"fn f({arg}) -> {dst} {{ {body}{expr} }}", expr
    arg = f"x {src}" if param else ""
    if literal:
        operand = f"{src}({value})"
    elif not param:
        body = f"var x {src} = {value}; "
        if form == "copy":
            body += f"var y {src} = x; "
    expr = f"{dst}({operand})"
    return "f.go", f"package p\nfunc f({arg}) {dst} {{ {body}return {expr} }}", expr


def _row(lang, group, source, expected):
    file, text, expr = source
    start = text.encode().rindex(expr.encode())
    return dict(language=lang, group=group, query=[file, text, start, start + len(expr.encode())], expected=expected)


def cases():
    for lang, types in _TYPES.items():
        for src, dst in product(types, repeat=2):
            low, high = _limits(types[src])
            left, right = _limits(types[dst])
            yield _row(lang, "parameter", _source(lang, src, dst, "parameter", None), _oracle(lang, src, dst))
            points = {-1, 0, 1, low, high, left - 1, left, left + 1, right - 1, right, right + 1}
            for value in sorted(n for n in points if low <= n <= high):
                for form in ("literal", "copy", "expression"):
                    # Go requires representable constants. Exercise wrapping
                    # with non-constant operands, never an invalid program.
                    if lang == "go" and form == "literal" and not left <= value <= right:
                        continue
                    yield _row(lang, form, _source(lang, src, dst, form, value),
                               _oracle(lang, src, dst, [value]))

    for dst in _TYPES["java"]:
        expr = f"({dst}) x"
        for x, y in product((-129, -1, 0, 127, 128, 255, 65536), repeat=2):
            text = f"class T {{ {dst} f(boolean b) {{ int x = b ? {x} : {y}; return {expr}; }} }}"
            yield _row("java", "choice", ("T.java", text, expr), _oracle("java", "int", dst, [x, y]))
        for center, early in product((-32768, -128, 0, 127, 32767, 65535), (False, True)):
            a, b = center - 2, center + 2
            if early:
                body = f"if (x < {a} || x > {b}) return 0; return {expr};"
            else:
                body = f"if (x >= {a} && x <= {b}) return {expr}; return 0;"
            text = f"class T {{ {dst} f(int x) {{ {body} }} }}"
            yield _row("java", "guard", ("T.java", text, expr),
                       _oracle("java", "int", dst, range(a, b + 1), interval=True))

    for lang, file, text, expr in (
        ("java", "T.java", "class T { int f(double x) { return (int) x; } }", "(int) x"),
        ("java", "T.java", "class T { float f(int x) { return (float) x; } }", "(float) x"),
        ("java", "T.java", "class T { int f(int x) { return x + 1; } }", "x + 1"),
        ("rust", "f.rs", "fn f(x: i32) -> usize { x as usize }", "x as usize"),
        ("rust", "f.rs", "fn f(x: f64) -> i8 { x as i8 }", "x as i8"),
        ("rust", "f.rs", "type u8 = u32; fn f(x: i16) -> u8 { x as u8 }", "x as u8"),
        ("go", "f.go", "package p\nfunc f(x int64) int { return int(x) }", "int(x)"),
        ("go", "f.go", "package p\nfunc f(x float32) int32 { return int32(x) }", "int32(x)"),
        ("go", "f.go", "package p\nfunc f(uint8 func(int) int) int { return uint8(1) }", "uint8(1)"),
        ("c", "f.c", "char f(int x) { return (char)x; }", "(char)x"),
        ("cpp", "f.cpp", "long f(int x) { return (long)x; }", "(long)x"),
    ):
        yield _row(lang, "control", (file, text, expr), None)


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _baseline(facts):
    for key in ("state", "value"):
        fact = facts[key]
        if fact["complete"]:
            if fact["kind"] == "integer":
                return dict(output=_points([fact["value"]]))
            if fact.get("elementKind") == "integer":
                return dict(output=_points(fact["value"]))
    fact = facts["constraints"]
    bounds = fact.get("interval", {})
    if fact["complete"] and all(bounds.get(k) is not None for k in ("lower", "upper")):
        return dict(output=_ranges((bounds["lower"], bounds["upper"])))
    return None


def _measure(mode, queries):
    from jstring import Inspector

    keys = "conversions" if mode == "conversions" else "value,state,constraints"
    cold = warm = 0
    answers = []
    for file, source, start, end in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        result = view.at(file, start, end, facts=keys)
        t1 = perf_counter_ns()
        repeat = view.at(file, start, end, facts=keys)
        t2 = perf_counter_ns()
        cold += t1 - t0
        warm += t2 - t1
        if result != repeat or result.get("byteOffset") != {"start": start, "end": end}:
            raise ValueError("unstable result or invalid selection")
        facts = result["facts"]
        if mode == "baseline":
            answers.append(_baseline(facts))
        else:
            fact = facts["conversions"]
            if fact["complete"]:
                if not fact.get("evidence") or fact["reasons"]:
                    raise ValueError("missing conversion evidence")
                answers.append({k: fact[k] for k in ("input", "output", "target", "preservation")})
            else:
                if not fact["reasons"] or fact.get("preservation", "unknown") != "unknown":
                    raise ValueError("unexplained incomplete conversion")
                answers.append(None)
    return answers, cold, warm


def run(mode, rows):
    queries = [row["query"] for row in rows]
    answers, cold, warm = _measure(mode, queries)
    scores = {}
    for row, answer in zip(rows, answers, strict=True):
        expected = row["expected"]
        by_language = scores.setdefault(row["language"], {})
        for key in (("control",) if expected is None else ("grid", row["group"])):
            count = by_language.setdefault(key, Counter())
            count["queries"] += 1
            if expected is None:
                count["abstained" if answer is None else "answered"] += 1
            else:
                count["expected_" + expected["preservation"]] += 1
                if answer is None:
                    count["unknown"] += 1
                elif answer["output"] != expected["output"]:
                    count["wrongOutput"] += 1
                else:
                    count["correctOutput"] += 1
                    if mode == "conversions":
                        count["correctFact" if answer == expected else "wrongFact"] += 1
    return dict(schema=1, mode=mode, inputSha256=_digest(queries), oracleSha256=_digest(rows),
                predictionSha256=_digest(answers), scores=scores, answers=answers, coldNs=cold, warmNs=warm)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=("freeze", "baseline", "conversions"), required=True)
    cli.add_argument("--cases", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    if args.mode == "freeze":
        rows = list(cases())
        with args.cases.open("x", encoding="utf-8") as f:
            json.dump(rows, f, sort_keys=True)
        print(_digest(rows))
        return
    if args.out is None:
        cli.error("measurement requires --out")
    rows = json.loads(args.cases.read_text(encoding="utf-8"))
    if _digest(rows) != _digest(list(cases())):
        raise ValueError("frozen oracle changed")
    report = run(args.mode, rows)
    args.out.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["scores"], sort_keys=True))


if __name__ == "__main__":
    main()
