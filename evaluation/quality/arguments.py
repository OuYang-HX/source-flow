"""Independent primitive-argument tables and explicit, inert interval documents."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns


# Rows are sources, columns are parameter types. I = same primitive,
# W = widening invocation conversion, X = no such invocation conversion.
_JAVA = ("byte", "short", "char", "int", "long", "float", "double", "boolean")
_JLS = ("IWXWWWWX", "XIXWWWWX", "XXIWWWWX", "XXXIWWWX",
        "XXXXIWWX", "XXXXXIWX", "XXXXXXIX", "XXXXXXXI")
_GO = ("int", "int32", "uint8", "byte", "rune", "float32", "float64", "bool", "string")
_RUST = ("i8", "i32", "u32", "usize", "f32", "bool", "char")
_TS = ("number", "string", "boolean")
_MODE = {"I": "identity", "W": "widening", "X": "mismatch", "C": "context"}
_SIZES = {"matrix": 203, "literals": 23, "multiple": 6, "protected": 26, "ranges": 14, "open": 12}


def _span(file, source, substring, start=0):
    lo = source.index(substring, start)
    return file, lo, lo+len(substring)


def _case(group, ext, types, args, *, variables=(), expected=None, interval=None, decision=None):
    """Build spans directly from the template, without consulting a parser."""
    names = [f"slot{i}" for i in range(len(types))]
    params = list(zip(names, types, strict=True))
    name = "line" if interval is not None else "tile"

    def function(label, pairs, expression):
        if ext == "java":
            args = ", ".join(t + " " + n for n, t in pairs)
            return f"static int {label}({args}){{return {expression};}}"
        if ext == "go":
            args = ", ".join(n + " " + t for n, t in pairs)
            return f"func {label}({args}) int {{return {expression}}}"
        if ext == "py":
            args = ", ".join(n if t is None else n + ": " + t for n, t in pairs)
            return f"def {label}({args}): return {expression}"
        args = ", ".join(n + ": " + t for n, t in pairs)
        if ext == "rs":
            return f"fn {label}({args})->i32{{{expression}}}"
        return f"function {label}({args}): number {{return {expression};}}"

    target = function(name, params, "4")
    site = name + "(" + ", ".join(args) + ")"
    caller = function("layout", variables, site)
    source = target + "\n" + caller + "\n"
    if ext == "java":
        source = "class Sheet {\n" + source + "}\n"
    if ext == "go":
        source = "package ui\n" + source
    file = "Sheet." + ext
    call = _span(file, source, site, source.index(caller))
    parameters = [_span(file, source, n) for n in names]
    start, actual = call[1]+len(name)+1, []
    for arg in args:
        actual.append(_span(file, source, arg, start))
        start = actual[-1][2]
    pairs = []
    if expected is not None:
        for index, (token, relation) in enumerate(expected):
            pairs.append((token, types[index], _MODE[relation]))
        decision = "incompatible" if any(t[2] == "mismatch" for t in pairs) else "compatible"
    return dict(group=group, file=file, source=source, call=call, target=_span(file, source, target),
                parameters=parameters, actual=actual, pairs=pairs, interval=interval, status=decision)


_LITERALS = (
    ("java", "int", "-4", "int", "I"), ("java", "long", "3", "int", "W"),
    ("java", "short", "3", "int", "X"), ("java", "boolean", "1", "int", "X"),
    ("java", "float", "5L", "long", "W"), ("java", "double", "1.25f", "float", "W"),
    ("java", "int", "'x'", "char", "W"), ("java", "char", "1", "int", "X"),
    ("java", "boolean", "true", "boolean", "I"),
    ("ts", "number", "-2", "number", "I"), ("ts", "string", "true", "boolean", "X"),
    ("ts", "number", '"2"', "string", "X"), ("ts", "string", "'left'", "string", "I"),
    ("go", "int8", "-3", "integer-literal", "C"), ("go", "uint8", "254", "integer-literal", "C"),
    ("go", "rune", "65", "integer-literal", "C"), ("go", "bool", "false", "bool", "C"),
    ("go", "string", "true", "bool", "X"), ("go", "string", '"round"', "string", "C"),
    ("rs", "i8", "7", "integer-literal", "C"), ("rs", "u8", "255", "integer-literal", "C"),
    ("rs", "bool", "true", "bool", "I"), ("rs", "i32", "true", "bool", "X"),
)

_PROTECTED = (
    ("java", "class T {static int pad(int n){return 1;} static int pad(boolean n){return 2;} "
             "static int ui(){return @pad(2)#;}}"),
    ("java", "class T {static int pad(Integer n){return 1;} static int ui(){return @pad(2)#;}}"),
    ("java", "class T {static int pad(int... n){return 1;} static int ui(){return @pad(2)#;}}"),
    ("java", "class T {static int pad(int n){return 1;} static int ui(){return @pad((int)2.0)#;}}"),
    ("java", "class T {static int pad(int n){return 1;} static int ui(){return @T.pad(2)#;}}"),
    ("java", "class T {static int pad(int n){return 1;} static int ui(){return @pad()#;}}"),
    ("java", "class T {static int pad(int n){return 1;} static int ui(){return @pad(other())#;}}"),
    ("ts", "function pad(n: number){return 1} function ui(){return @pad(null)#}"),
    ("ts", "function pad(n: number){return 1} function ui(){return @pad(undefined)#}"),
    ("ts", "function pad(n: any){return 1} function ui(){return @pad(2)#}"),
    ("ts", "function pad(n: number|string){return 1} function ui(){return @pad(true)#}"),
    ("ts", "function pad(n: number=3){return 1} function ui(){return @pad(2)#}"),
    ("ts", "function pad(n?: number){return 1} function ui(){return @pad()#}"),
    ("ts", "function pad(n: number){return 1} function ui(pad: any){return @pad('left')#}"),
    ("ts", "function pad(n: number){return 1} function ui(){return @pad(...[3])#}"),
    ("go", "package ui\nfunc pad(n int8)int{return 1}\nfunc use()int{return @pad(128)#}\n"),
    ("go", "package ui\nfunc pad(n int32)int{return 1}\nfunc use()int{return @pad(int32(4))#}\n"),
    ("go", "package ui\nfunc pad(n int)int{return 1}\nfunc use(pad func(bool)int)int{return @pad(true)#}\n"),
    ("go", "package ui\nfunc pad(n ...int)int{return 1}\nfunc use()int{return @pad(5)#}\n"),
    ("rs", "fn pad(n:i32)->i32{1} fn ui()->i32{@pad(4 as i32)#}"),
    ("rs", "fn pad(n:i8)->i32{1} fn ui()->i32{@pad(128)#}"),
    ("rs", "fn pad<T>(n:T)->i32{1} fn ui()->i32{@pad(true)#}"),
    ("rs", "fn pad(n:i32)->i32{1} fn ui(pad:fn(bool)->i32)->i32{@pad(true)#}"),
    ("py", "def pad(n: int): return 1\ndef ui(): return @pad('wide')#\n"),
    ("py", "def pad(n=4): return 1\ndef ui(): return @pad()#\n"),
    ("py", "def pad(n): return 1\ndef ui(): return @pad(n=3)#\n"),
)


def fixtures():
    for lang, vocabulary in (("java", _JAVA), ("go", _GO), ("rs", _RUST), ("ts", _TS)):
        for i, j in product(range(len(vocabulary)), repeat=2):
            actual, required = vocabulary[i], vocabulary[j]
            alias = lang == "go" and {actual, required} in ({"uint8", "byte"}, {"int32", "rune"})
            relation = _JLS[i][j] if lang == "java" else "I" if i == j or alias else "X"
            yield _case("matrix", lang, [required], ["v"], variables=[("v", actual)],
                        expected=[(actual, relation)])
    for lang, formal, arg, token, relation in _LITERALS:
        yield _case("literals", lang, [formal], [arg], expected=[(token, relation)])
    for lang, formals, args, pairs in (
        ("java", ["double", "boolean"], ["3", "true"], [("int", "W"), ("boolean", "I")]),
        ("java", ["boolean", "int"], ["4", "false"], [("int", "X"), ("boolean", "X")]),
        ("go", ["int16", "bool"], ["9", "true"], [("integer-literal", "C"), ("bool", "C")]),
        ("rs", ["i32", "bool"], ["31", "false"], [("integer-literal", "C"), ("bool", "I")]),
        ("ts", ["number", "boolean"], ["7", "'m'"], [("number", "I"), ("string", "X")]),
        ("ts", ["string", "number", "boolean"], ['"n"', "8", "true"],
         [("string", "I"), ("number", "I"), ("boolean", "I")]),
    ):
        yield _case("multiple", lang, formals, args, expected=pairs)
    for lang, marked in _PROTECTED:
        file = "Sheet." + lang
        yield dict(group="protected", file=file, source=marked.replace("@", "").replace("#", ""),
                   call=(file, marked.index("@"), marked.index("#")-1), status="unknown", interval=None)

    for lang, formal, value, lo, hi, decision in (
        ("java", "int", -3, -3, 3, "within"), ("java", "int", 4, -3, 3, "outside"),
        ("java", "long", 7, 2, 7, "within"), ("go", "int8", 6, 3, 6, "within"),
        ("go", "uint8", 2, 3, 6, "outside"), ("rs", "i32", 7, 7, 7, "within"),
        ("rs", "u8", 8, 7, 7, "outside"), ("ts", "number", -4, -3, 8, "outside"),
        ("ts", "number", 8, -3, 8, "within"), ("py", None, 0, 0, 4, "within"),
        ("py", None, 5, 0, 4, "outside"), ("py", None, -1, 0, 4, "outside"),
    ):
        yield _case("ranges", lang, [formal], [str(value)], interval=(0, lo, hi, "valid"), decision=decision)
    yield _case("ranges", "java", ["int", "int"], ["2", "7"], interval=(1, 0, 6, "valid"), decision="outside")
    yield _case("ranges", "ts", ["number", "number"], ["4", "9"],
                interval=(0, 0, 4, "valid"), decision="within")
    for i, variant in enumerate(("absent", "foreign", "wrong-target", "wrong-formal", "inverted", "bool-bound")):
        lo = 7 if variant == "inverted" else True if variant == "bool-bound" else 0
        yield _case("open", "java", ["int"], [str(i+21)], interval=(0, lo, 6, variant), decision="unknown")
    for lang, formal, arg in (("ts", "number", "2.5"), ("py", None, "True"), ("java", "int", "true"),
                              ("java", "double", "17"), ("go", "uint8", "999")):
        yield _case("open", lang, [formal], [arg], interval=(0, 0, 3, "valid"), decision="unknown")
    yield _case("open", "rs", ["i32"], ["v"], variables=[("v", "i32")],
                interval=(0, 0, 3, "valid"), decision="unknown")


def freeze():
    groups, expected, digest, seen = Counter(), Counter(), sha256(), set()
    for case in fixtures():
        key = case["file"], case["source"]
        if key in seen:
            raise ValueError("duplicate fixture")
        seen.add(key)
        groups[case["group"]] += 1
        expected[case["status"]] += 1
        digest.update((json.dumps(case, sort_keys=True) + "\n").encode())
    if groups != _SIZES:
        raise ValueError("denominators changed")
    return dict(schema=1, groups=groups, cases=len(seen), expected=expected,
                inputsSha256=digest.hexdigest(), scorerSha256=sha256(Path(__file__).read_bytes()).hexdigest())


def _old(flow, file, node, unit):
    from jstring import arity

    resolver = flow.resolver
    count = arity.describe(resolver, file, node, unit)
    facts = []
    if count["complete"] and count["contract"] == "compatible":
        try:
            target = resolver.resolve(file, node)
        except ValueError:
            target = None
        if target:
            for formal, arg in zip(target.params, target.arguments, strict=True):
                facts.extend([resolver.types.describe(file, formal), resolver.types.describe(file, arg)])
    return dict(arity=count, types=facts)


def _document(case, view, node):
    from jstring import Inspector
    from jstring.arguments import IntegerRange

    index, lo, hi, mode = case["interval"]
    if mode == "absent":
        return None
    if mode == "foreign":
        view = Inspector({case["file"]: case["source"]})
    target = view.evaluator.exact_node(*case["target"])
    param = view.evaluator.exact_node(*case["parameters"][index])
    if target is None or param is None:
        raise ValueError("invalid teaching anchor")
    return IntegerRange(case["file"], node if mode == "wrong-target" else target,
                        node if mode == "wrong-formal" else param, lo, hi)


def _check(case, result):
    kind = "argument-range" if case["interval"] else "argument-types"
    fields = {"kind", "status", "complete", "reasons", "target", "call"}
    fields |= {"index", "parameter", "argument"} if case["interval"] else {"arguments"}
    if set(result) != fields or result["kind"] != kind:
        return "shape"
    if result["status"] != case["status"]:
        return "unresolved" if result["status"] == "unknown" else "wrong"
    uncertain = case["status"] == "unknown"
    if result["complete"] is not (not uncertain) or bool(result["reasons"]) != uncertain:
        return "certainty"
    if uncertain:
        keys = ["call", "target"] + (["index", "parameter", "argument"] if case["interval"] else [])
        if result.get("arguments", []) or any(result[k] is not None for k in keys):
            return "partial"
        return "guarded"

    def location(span):
        file, lo, hi = span
        return dict(file=file, byteOffset=dict(start=lo, end=hi), line=case["source"].count("\n", 0, lo)+1)

    if result["call"] != location(case["call"]) or result["target"] != location(case["target"]):
        return "declaration"
    if case["interval"]:
        i = case["interval"][0]
        if (result["index"] != i or result["parameter"] != location(case["parameters"][i])
                or result["argument"] != location(case["actual"][i])):
            return "interval-site"
    else:
        rows = [dict(index=i, actual=a, expected=b, relation=r,
                     parameter=location(case["parameters"][i]), argument=location(case["actual"][i]))
                for i, (a, b, r) in enumerate(case["pairs"])]
        if result["arguments"] != rows:
            return "pair"
    return "matched"


def run(baseline):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if not baseline:
        from jstring.arguments import check_range, describe

    grouped, counts, errors, report = defaultdict(Counter), Counter(), [], freeze()
    cold = warm = size = 0
    for i, case in enumerate(fixtures()):
        try:
            file = case["file"]
            view = Inspector({file: case["source"]})
            ev = view.evaluator
            node = ev.exact_node(*case["call"])
            if node is None:
                raise ValueError("missing exact call")
            unit = view._unit(enclosing(node), ev.language_of(file))
            flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
            query, args = (_old if baseline else describe), (flow, file, node, unit)
            if not baseline and case["interval"]:
                query, args = check_range, (view, file, node, _document(case, view, node))
            start = perf_counter_ns()
            first = query(*args)
            middle = perf_counter_ns()
            repeat = query(*args)
            end = perf_counter_ns()
            cold += middle - start
            warm += end - middle
            size += len(json.dumps(first, separators=(",", ":"), sort_keys=True).encode())
            if baseline:
                typed = first["types"] and all(r["complete"] for r in first["types"])
                outcome = "paired-types" if typed else "arity-only" if first["arity"]["complete"] else "open"
            else:
                outcome = _check(case, first)
            if first != repeat:
                outcome = "unstable"
        except Exception as exc:
            outcome = "error-" + type(exc).__name__
        counts[outcome] += 1
        grouped[case["group"]][outcome] += 1
        if outcome not in {"paired-types", "arity-only", "open", "matched", "guarded"}:
            errors.append(dict(index=i, outcome=outcome))
    return dict(report, fact="types+arity" if baseline else "arguments", outcomes=counts,
                byGroup=dict(grouped), failures=errors, coldMs=cold/1e6, warmMs=warm/1e6, factBytes=size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--freeze", action="store_true")
    options.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    result = freeze() if args.freeze else run(args.baseline)
    print(json.dumps(result, sort_keys=True, indent=2))
    if result.get("failures"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
