"""Hand-counted Unicode lengths, literal operators and optional unit documents."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns


_UNITS = ("unicode-scalars", "utf8-bytes", "utf16-units")
_SEMANTICS = {
    "java": (".length()", "utf16-units", 2),
    "js": (".length", "utf16-units", 2),
    "ts": (".length", "utf16-units", 2),
    "tsx": (".length", "utf16-units", 2),
    "ets": (".length", "utf16-units", 2),
    "py": ("len()", "code-points", 0),
    "go": ("len()", "bytes", 1),
    "rs": (".len()", "bytes", 1),
}

# Raw Unicode spelling, scalar values, UTF-8 bytes, UTF-16 code units.
# Never derive these expected counts from the host's encoders.
_TEXT = (
    ("", 0, 0, 0), ("Grid", 4, 4, 4), ("é", 1, 2, 1), ("e\u0301", 2, 3, 2),
    ("字", 1, 3, 1), ("🧭", 1, 4, 2), ("🇵🇹", 2, 8, 4), ("字🧭A", 3, 8, 4),
    ("👩\u200d💻", 3, 11, 5), ("A\u0308🧭中", 4, 10, 5), ("👍🏾", 2, 8, 4), ("✈\ufe0f", 2, 6, 2),
)
_BARE = (("Caption", 7, 7, 7), ("层🧭", 2, 7, 3), ("u\u0308", 2, 3, 2))
_REQUIRE = (("Map", 3, 3, 3), ("页", 1, 3, 1), ("🙂A", 2, 5, 3))
_GROUPS = {"direct": 96, "bare": 24, "grouped": 8, "escape": 8, "joined": 14,
           "documents": 72, "open": 40, "invalid": 6}


def _span(source, phrase, start=0):
    # Byte offsets alone use the source encoding.
    data = source.encode()
    fragment = phrase.encode()
    start = data.index(fragment, start)
    return start, start + len(fragment)


def _source(ext, expr, bare=False, variable=False):
    name = "caption" if bare else "width"
    if ext == "java":
        ty = "String" if bare else "int"
        arg = "String value" if variable else ""
        return f"class Label {{ static {ty} {name}({arg}) {{ return {expr}; }} }}"
    if ext == "py":
        arg = "value" if variable else ""
        return f"def {name}({arg}):\n    return {expr}\n"
    if ext == "go":
        ty = "string" if bare else "int"
        arg = "value string" if variable else ""
        return f"package ui\nfunc {name}({arg}) {ty} {{ return {expr} }}\n"
    if ext == "rs":
        ty = "&'static str" if bare else "usize"
        arg = "value: &str" if variable else ""
        return f"fn {name}({arg}) -> {ty} {{ {expr} }}"
    suffix = "" if ext == "js" else ": string" if bare else ": number"
    arg = ("value" if ext == "js" else "value: string") if variable else ""
    return f"function {name}({arg}){suffix} {{ return {expr}; }}"


def _case(group, ext, operand, counts, *, document=None, bare=False, variable=False):
    operation, basis, index = _SEMANTICS[ext]
    expr = operand if bare else f"len({operand})" if operation == "len()" else operand + operation
    source = _source(ext, expr, bare, variable)
    selected = _span(source, expr)
    expected = None
    if counts is not None:
        native = _UNITS[index]
        comparison = None
        if document is not None:
            i = _UNITS.index(document)
            status = "same-unit" if index == i else "equal-count" if counts[index] == counts[i] else "different-count"
            comparison = dict(unit=document, count=counts[i], sameUnit=index == i, sameCount=counts[index] == counts[i],
                              status=status)
        expected = dict(operation=None if bare else operation, basis=None if bare else basis,
                        unit=None if bare else native, count=None if bare else counts[index],
                        counts=dict(zip(_UNITS, counts, strict=True)), comparison=comparison)
    return dict(group=group, file="Label." + ext, source=source, selected=selected,
                operand=_span(source, operand, selected[0]), expected=expected, document=document)


_OPEN = (
    ("java", 'class Label { static int width() { return @new String("Grid").length()@; } }'),
    ("js", r'function width(){return @"\uD800".length@;}'),
    ("js", 'function width(){return @["abc"].length@;}'),
    ("ts", 'function width(): number {return @"abc"?.length@;}'),
    ("ts", 'function width(): number {return @\x60abc\x60.length@;}'),
    ("tsx", 'function caption(){return <label title=@"A&amp;B"@/>;}'),
    ("ets", 'function width(): number {return @"abc"[0].length@;}'),
    ("py", 'def width(len): return @len("a")@\n'),
    ("py", 'def len(s): return 1\ndef width(): return @len("a")@\n'),
    ("py", 'def width(): return @len(b"abc")@\n'),
    ("py", '# coding: latin-1\ndef width(): return @len("é")@\n'),
    ("go", 'package ui\nfunc len(s string) int {return 1}\nfunc width() int {return @len("a")@}\n'),
    ("go", 'package ui\nfunc width(len func(string) int) int {return @len("b")@}\n'),
    ("go", 'package ui\nfunc width() int {return @len("\\xff")@}\n'),
    ("rs", 'fn width() -> usize { @b"abc".len()@ }'),
    ("rs", 'fn width() -> usize { @r"abc".len()@ }'),
)


def fixtures():
    for ext in _SEMANTICS:
        for text, *counts in _TEXT:
            yield _case("direct", ext, '"' + text + '"', counts)
        for text, *counts in _BARE:
            yield _case("bare", ext, '"' + text + '"', counts, bare=True)
        yield _case("grouped", ext, '("δ")', (1, 2, 1))
        yield _case("escape", ext, r'"A\t中"', (3, 5, 3))
        if ext != "rs":
            yield _case("joined", ext, '("A" + "𐐷")', (2, 5, 3))
            yield _case("joined", ext, '("a" + "\u0308")', (2, 3, 2))
        for (text, *counts), unit in product(_REQUIRE, _UNITS):
            yield _case("documents", ext, '"' + text + '"', counts, document=unit)
        yield _case("open", ext, "value", None, variable=True)
        yield _case("open", ext, '"' + "x" * 257 + '"', None)
        yield _case("open", ext, '"' + "界" * 257 + '"', None)
    for ext, marked in _OPEN:
        before, expr, after = marked.split("@")
        source = before + expr + after
        yield dict(group="open", file="Label." + ext, source=source, selected=_span(source, expr),
                   operand=None, expected=None, document=None)
    for i, mode in enumerate(("foreign", "wrong-file", "wrong-node", "bad-unit", "literal", "wrong-doc")):
        yield _case("invalid", "java", f'"Row{i}"', None, document=mode, bare=mode == "literal")


def freeze():
    groups, labels, seen, digest = Counter(), Counter(), set(), sha256()
    for case in fixtures():
        key = case["file"], case["source"], case["document"]
        if key in seen:
            raise ValueError("duplicate teaching query")
        seen.add(key)
        groups[case["group"]] += 1
        expected = case["expected"]
        if expected is None:
            labels["unknown"] += 1
        elif comparison := expected["comparison"]:
            labels[comparison["status"]] += 1
        else:
            labels["facts-only"] += 1
        digest.update((json.dumps(case, sort_keys=True) + "\n").encode())
    distinct = len({key[:2] for key in seen})
    if groups != _GROUPS or distinct != 220:
        raise ValueError("denominator changed")
    return dict(schema=1, groups=groups, labels=labels, queries=len(seen), sources=distinct,
                inputsSha256=digest.hexdigest(), scorerSha256=sha256(Path(__file__).read_bytes()).hexdigest())


def _legacy(flow, file, node, unit, case):
    text = None
    if case["operand"] is not None:
        text = flow.ev.at(file, *case["operand"]).kind
    value = unit.value(node)
    return dict(operand=text, selected=value.get("kind") if value["complete"] else None)


def _document(case, node, view):
    from jstring import Inspector
    from jstring.units_of_text import TextRequirement

    kind, file = case["document"], case["file"]
    if kind is None:
        return None
    if kind == "wrong-doc":
        return {"unit": _UNITS[0]}
    if kind == "foreign":
        node = Inspector({file: case["source"]}).evaluator.exact_node(file, *case["selected"])
    if kind == "wrong-node":
        node = view.evaluator.exact_node(file, *case["operand"])
    if kind == "wrong-file":
        file = "Other.java"
    unit = "columns" if kind == "bad-unit" else kind if kind in _UNITS else _UNITS[0]
    return TextRequirement(file, node, unit)


def _score(case, result):
    keys = {"kind", "complete", "status", "reasons", "expression", "operand", "operation",
            "basis", "counts", "unit", "count", "comparison"}
    if set(result) != keys or result["kind"] != "text-units":
        return "shape"
    if result["status"] == "unknown":
        if result["complete"] is not False or not result["reasons"] or any(
                result[k] is not None for k in keys - {"kind", "complete", "status", "reasons"}):
            return "partial"
        return "guarded" if case["expected"] is None else "unresolved"
    if case["expected"] is None:
        return "unexpected"
    if result["status"] != "known" or result["complete"] is not True or result["reasons"] != []:
        return "certainty"

    def site(span):
        lo, hi = span
        return dict(file=case["file"], line=case["source"].encode().count(b"\n", 0, lo)+1,
                    byteOffset=dict(start=lo, end=hi))

    if result["expression"] != site(case["selected"]) or result["operand"] != site(case["operand"]):
        return "anchor"
    for key, expected in case["expected"].items():
        if json.dumps(result[key], sort_keys=True) != json.dumps(expected, sort_keys=True):
            return "wrong-" + key
    return "matched"


def run(baseline):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if not baseline:
        from jstring.units_of_text import describe

    report, outcomes, grouped, languages = freeze(), Counter(), defaultdict(Counter), defaultdict(Counter)
    cold = warm = 0
    size = None if baseline else 0
    errors = []
    for i, case in enumerate(fixtures()):
        try:
            file = case["file"]
            view = Inspector({file: case["source"]})
            ev = view.evaluator
            node = ev.exact_node(file, *case["selected"])
            if node is None:
                raise ValueError("missing source anchor")
            unit = view._unit(enclosing(node), ev.language_of(file))
            flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
            if baseline:
                query, kw = _legacy, {"case": case}
            else:
                query, kw = describe, {"requirement": _document(case, node, view)}
            start = perf_counter_ns()
            first = query(flow, file, node, unit, **kw)
            middle = perf_counter_ns()
            repeat = query(flow, file, node, unit, **kw)
            end = perf_counter_ns()
            cold += middle - start
            warm += end - middle
            if baseline:
                outcome = "integer" if first["selected"] == "integer" else (
                    "constant" if first["operand"] == "constant" else "open")
            else:
                outcome = _score(case, first)
                size += len(json.dumps(first, sort_keys=True, separators=(",", ":")).encode())
            if first != repeat:
                outcome = "unstable"
        except Exception as exc:
            outcome = "error-" + type(exc).__name__
        outcomes[outcome] += 1
        grouped[case["group"]][outcome] += 1
        languages[case["file"].split(".")[-1]][outcome] += 1
        if outcome not in {"integer", "constant", "open", "matched", "guarded"}:
            errors.append(dict(index=i, group=case["group"], outcome=outcome))
    return dict(report, fact="string+value" if baseline else "units-of-text", outcomes=outcomes,
                byGroup=dict(grouped), byLanguage=dict(languages), failures=errors,
                coldMs=cold/1e6, warmMs=warm/1e6, factBytes=size)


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
