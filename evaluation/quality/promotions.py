"""Handwritten operand truth tables for a tiny, standalone teaching fragment."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns


# Lower case represents signed, upper case unsigned. The tables below are
# independent of the analysis, including the conservative '?' entries.
_NATIVE = dict(zip("cCsSiIlLqQ", (
    "signed char", "unsigned char", "short", "unsigned short", "int", "unsigned int",
    "long", "unsigned long", "long long", "unsigned long long"), strict=True))
_JAVA = dict(zip("bsCil", ("byte", "short", "char", "int", "long"), strict=True))
_JAVA_COMMON = ("iiiil", "iiiil", "iiiil", "iiiil", "lllll")
_NAMES = ("i16-l32-ll64", "i32-l32-ll64", "i32-l64-ll64")
_BITS = {None: None, "java": (8, 16, 16, 32, 64), _NAMES[0]: (8, 16, 16, 32, 64),
         _NAMES[1]: (8, 16, 32, 32, 64), _NAMES[2]: (8, 16, 32, 64, 64)}

# Columns c C s S i I l L q Q. No machine-width default.
_PROMOTED = {None: "i?i?iIlLqQ", _NAMES[0]: "iiiIiIlLqQ",
             _NAMES[1]: "iiiiiIlLqQ", _NAMES[2]: "iiiiiIlLqQ"}
# Rows and columns i I l L q Q, after each side's independent promotion.
_COMMON = {
    None: ("iIlLqQ", "II?L?Q", "l?lLqQ", "LLLL?Q", "q?q?qQ", "QQQQQQ"),
    _NAMES[0]: ("iIlLqQ", "IIlLqQ", "lllLqQ", "LLLLqQ", "qqqqqQ", "QQQQQQ"),
    _NAMES[1]: ("iIlLqQ", "IILLqQ", "lLlLqQ", "LLLLqQ", "qqqqqQ", "QQQQQQ"),
    _NAMES[2]: ("iIlLqQ", "IIlLqQ", "lllLqQ", "LLLLQQ", "qqqQqQ", "QQQQQQ"),
}
_MODEL_PAIRS = ("IS", "IC", "Il", "Lq", "Iq", "CS", "Si", "SS", "lI", "qL")
_COMPARE = {"<", "<=", ">", ">=", "==", "!="}


def _span(source, phrase, start=0):
    lo = source.index(phrase, start)
    return lo, lo + len(phrase)


def _case(group, ext, pair, first, common, *, op="+", model=None, values=(None, None),
          preserved=(None, None), locals_=()):
    java = ext == "java"
    tokens = _JAVA if java else _NATIVE
    args, statements, terms = [], [], []
    names = ("left", "right")
    for i, code in enumerate(pair):
        name, value = names[i], values[i]
        declaration = tokens[code] + " " + name
        if value is None:
            args.append(declaration)
            terms.append(name)
        elif i in locals_:
            statements.append(f"{declaration} = {value}; ")
            terms.append(name)
        else:
            terms.append(value)
    params = ", ".join(args) if args else "" if java else "void"
    expr = f"{terms[0]} {op} {terms[1]}"
    result = "long" if java else "long long"
    if op in _COMPARE:
        result = {"c": "int", "cpp": "bool", "java": "boolean"}[ext]
    body = "".join(statements) + "return " + expr + ";"
    source = f"{result} layout({params}) {{ {body} }}"
    if java:
        source = "class Sheet { static " + source + " }"
    position = _span(source, expr, source.index("return "))
    case = dict(group=group, file="Sheet." + ext, source=source, position=position,
                model=model, expected=None)
    if common == "?":
        return case
    rows = []
    for i, (original, promoted) in enumerate(zip(pair, first, strict=True)):
        signed = original.islower()
        promoted_signed = promoted.islower()
        final_signed = common.islower()
        offset = position[0] if not i else position[1] - len(terms[1])
        rows.append(dict(sourceType=tokens[original], promotedType=tokens[promoted],
                         convertedType=tokens[common], promotionSignChange=signed != promoted_signed,
                         conversionSignChange=promoted_signed != final_signed,
                         signednessChanged=signed != final_signed, rangePreserved=not signed or final_signed,
                         constantPreserved=preserved[i], expression=(offset, offset + len(terms[i])),
                         declaration=_span(source, names[i]) if terms[i] == names[i] else None,
                         initializer=_span(source, values[i], source.index(names[i])) if i in locals_ else None))
    profile = "java" if java else model
    keys = ("byte", "short", "char", "int", "long") if java else ("char", "short", "int", "long", "long long")
    widths = dict(zip(keys, _BITS[profile], strict=True)) if profile is not None else None
    status = "unchanged" if pair == first == common * 2 else "converted"
    case["expected"] = dict(operator=op, operands=rows, status=status, model=profile or "portable",
                            widths=widths, commonType=tokens[common],
                            resultType=result if op in _COMPARE else tokens[common])
    return case


def _native(group, ext, pair, model=None):
    first = "".join(_PROMOTED[model][tuple(_NATIVE).index(c)] for c in pair)
    if "?" in first:
        common = "?"
    else:
        i, j = ("iIlLqQ".index(c) for c in first)
        common = _COMMON[model][i][j]
    return _case(group, ext, pair, first, common, op="|" if model else "+", model=model)


def _constants():
    # Explicit per-literal preservation, independent of range inclusion.
    for ext in ("c", "cpp"):
        for pair, op, raw, common, preserved in (
            ("iI", "+", ("-1", "4U"), "I", (False, True)),
            ("iI", "-", ("1", "4u"), "I", (True, True)),
            ("Ii", "<", ("0U", "-7"), "I", (True, False)),
            ("Li", ">=", ("3UL", "0"), "L", (True, True)),
            ("qQ", "!=", ("-9LL", "1ULL"), "Q", (False, True)),
            ("lL", "^", ("-8L", "7UL"), "L", (False, True)),
            ("ii", "*", ("-3", "8"), "i", (True, True)),
            ("il", "&", ("1", "2L"), "l", (True, True)),
            ("iI", "<=", ("-2", None), "I", (False, None)),
            ("iI", ">", (None, "4U"), "I", (None, True)),
        ):
            yield _case("literals", ext, pair, pair, common, op=op, values=raw, preserved=preserved)
        for value, expected in (("-6", False), ("6", True)):
            yield _case("locals", ext, "iI", "iI", "I", op="==", values=(value, None),
                        preserved=(expected, None), locals_=(0,))
        yield _case("locals", ext, "sI", "iI", "I", op="+", values=("-4", None),
                    preserved=(False, None), locals_=(0,))
    for pair, op, raw, common in (("il", "<", ("-2", "7L"), "l"),
                                  ("ii", "*", ("3", "4"), "i"),
                                  ("Ci", "-", ("'Z'", "4"), "i"),
                                  ("ls", "&", ("2L", None), "l")):
        yield _case("literals", "java", pair, common * 2, common, op=op, values=raw,
                    preserved=(True, None if raw[1] is None else True))
    yield _case("locals", "java", "bC", "ii", "i", op="+", values=("-5", "7"),
                preserved=(True, True), locals_=(0, 1))


_SHARED = (
    "int cell(char x){return @x + 1@;}",
    "typedef int Length; int cell(Length x){return @x + 2@;}",
    "enum Style {A, B}; int cell(enum Style x){return @x + 3@;}",
    "#define WIDTH 2\nint cell(int x){return @x + WIDTH@;}",
    "double cell(double x){return @x + 4@;}",
    "int cell(short x){return @(int)x + 1@;}",
    "int cell(int x){return @(x + 1) * 2@;}",
    "int cell(int x){return @x << 2@;}",
    "int cell(int x){return @x && 1@;}",
    "unsigned cell(void){return @-4U + 3@;}",
    "unsigned cell(void){return @0xffU + 1@;}",
    "unsigned cell(void){return @65536 + 1U@;}",
)
_OPEN = (
    ("java", "class Sheet {static int cell(Integer x){return @x + 2@;}}", None),
    ("java", "class Sheet {static float cell(float x){return @x + 1@;}}", None),
    ("java", 'class Sheet {static String cell(int x){return @x + "px"@;}}', None),
    ("java", "class Sheet {static int cell(char x){return @(int)x + 1@;}}", None),
    ("java", "class Sheet {static int cell(int x){return @(x + 1) * 2@;}}", None),
    ("java", "class Sheet {static int cell(int x){return @x >>> 2@;}}", None),
    ("java", "class Sheet {static boolean cell(boolean x){return @x & true@;}}", None),
    ("java", "class Sheet {static int cell(int x){return @x + 1@;}}", _NAMES[1]),
    ("c", "int cell(_Bool x){return @x + 4@;}", None),
    ("cpp", "int cell(bool x){return @x + 4@;}", None),
    ("c", "int cell(int x){return @x + 1@;}", "host"),
    ("go", "package ui\nfunc cell(x int) int {return @x + 1@}\n", None),
)
_SIZES = {"java": 25, "portable": 200, "explicit": 60, "literals": 24, "locals": 7, "guards": 36}


def fixtures():
    for i, j in product(range(5), repeat=2):
        common = _JAVA_COMMON[i][j]
        yield _case("java", "java", tuple(_JAVA)[i] + tuple(_JAVA)[j], common * 2, common)
    for ext in ("c", "cpp"):
        for a, b in product(_NATIVE, repeat=2):
            yield _native("portable", ext, a + b)
        for pair, model in product(_MODEL_PAIRS, _NAMES):
            yield _native("explicit", ext, pair, model)
    yield from _constants()
    guards = [(ext, example, None) for ext in ("c", "cpp") for example in _SHARED]
    for ext, marked, model in (*guards, *_OPEN):
        left, expr, right = marked.split("@")
        yield dict(group="guards", file="Sheet." + ext, source=left + expr + right,
                   position=(len(left), len(left) + len(expr)), model=model, expected=None)


def freeze():
    groups, counts, seen, digest = Counter(), Counter(), set(), sha256()
    for case in fixtures():
        key = case["file"], case["source"], case["model"]
        if key in seen:
            raise ValueError("duplicate query")
        seen.add(key)
        groups[case["group"]] += 1
        target = case["expected"]
        counts[target["status"] if target else "unknown"] += 1
        digest.update((json.dumps(case, sort_keys=True) + "\n").encode())
    distinct = len({pair[:2] for pair in seen})
    if groups != _SIZES or distinct != 312:
        raise ValueError("denominator changed")
    return dict(schema=1, sources=distinct, queries=len(seen), groups=groups, expected=counts,
                inputsSha256=digest.hexdigest(), scorerSha256=sha256(Path(__file__).read_bytes()).hexdigest())


def _old(flow, file, node, unit):
    types = flow.resolver.types
    operands = [node.child_by_field_name(field) for field in ("left", "right")]
    return dict(expression=types.describe(file, node), operands=[types.describe(file, n) for n in operands],
                values=[unit.value(n) for n in operands])


def _score(case, result):
    expected = case["expected"]
    status = expected["status"] if expected else "unknown"
    if status != result["status"]:
        return "unresolved" if result["status"] == "unknown" else "wrong"
    if result["kind"] != "integer-promotions" or result["complete"] is not bool(expected):
        return "certainty"
    if not expected:
        slots = ("expression", "operator", "commonType", "resultType", "model", "widths")
        if not result["reasons"] or result["operands"] or any(result[k] is not None for k in slots):
            return "partial"
        return "guarded"

    def anchor(offset):
        if offset is None:
            return None
        lo, hi = offset
        return dict(file=case["file"], byteOffset=dict(start=lo, end=hi), line=case["source"].count("\n", 0, lo)+1)

    rows = []
    for operand in expected["operands"]:
        row = dict(operand)
        for key in ("expression", "declaration", "initializer"):
            row[key] = anchor(row[key])
        rows.append(row)
    target = dict(expected, kind="integer-promotions", complete=True, reasons=[], operands=rows,
                  expression=anchor(case["position"]))
    if result != target:
        return "operand" if result["operands"] != rows else "context"
    return "matched"


def run(baseline):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if not baseline:
        from jstring.promotions import describe
    report, outcomes, grouped, failures = freeze(), Counter(), defaultdict(Counter), []
    cold = warm = size = 0
    for index, case in enumerate(fixtures()):
        try:
            file = case["file"]
            view = Inspector({file: case["source"]})
            ev = view.evaluator
            node = ev.exact_node(file, *case["position"])
            if node is None or node.type != "binary_expression":
                raise ValueError("teaching anchor is not a binary expression")
            unit = view._unit(enclosing(node), ev.language_of(file))
            flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
            action, options = (_old, {}) if baseline else (describe, {"model": case["model"]})
            start = perf_counter_ns()
            first = action(flow, file, node, unit, **options)
            middle = perf_counter_ns()
            repeat = action(flow, file, node, unit, **options)
            end = perf_counter_ns()
            cold += middle - start
            warm += end - middle
            size += len(json.dumps(first, sort_keys=True, separators=(",", ":")).encode())
            if baseline:
                paired = all(row["complete"] for row in first["operands"])
                outcome = "three-types" if paired and first["expression"]["complete"] else (
                    "paired-types" if paired else "open")
            else:
                outcome = _score(case, first)
            if first != repeat:
                outcome = "unstable"
        except Exception as exc:
            outcome = "error-" + type(exc).__name__
        outcomes[outcome] += 1
        grouped[case["group"]][outcome] += 1
        if outcome not in {"matched", "guarded", "three-types", "paired-types", "open"}:
            failures.append(dict(index=index, outcome=outcome))
    return dict(report, fact="types+values" if baseline else "promotions", outcomes=outcomes,
                byGroup=dict(grouped), failures=failures, coldMs=cold/1e6, warmMs=warm/1e6, factBytes=size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--freeze", action="store_true")
    options.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    result = freeze() if args.freeze else run(args.baseline)
    print(json.dumps(result, indent=2, sort_keys=True))
    if result.get("failures"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
