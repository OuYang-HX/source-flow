"""Frozen C23 and C++23 text measures, with independent hand-counted unit triples."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


INPUTS = "1f1e2c2cfaee968e9f824bbe130dd21f3f96d2d28321e652303e2f77a32dc23e"
LABELS = "d21346b88d39bf7e1dd4a72db0d3f0a38ac78c5c60dbd4294a31c4db3e510e54"
_UNITS = ("unicode-scalars", "utf8-bytes", "utf16-units")
_STANDARDS = {"c": "C23", "cpp": "C++23"}
# Each row is an explicit UTF-8 spelling, an explicit UTF-16 spelling and
# independent counts (scalars, UTF-8 octets, UTF-16 code units).
_TEXTS = (
    ("", "", (0, 0, 0)),
    ("Grid", "Grid", (4, 4, 4)),
    (r"\xC3\xA9", r"\x00E9", (1, 2, 1)),
    (r"e\xCC\x81", r"e\x0301", (2, 3, 2)),
    (r"\xE8\xA1\x8C", r"\x884C", (1, 3, 1)),
    (r"\xF0\x9F\x8E\xA8", r"\xD83C\xDFA8", (1, 4, 2)),
    (r"R\xF0\x9F\x8E\xA8\xC3\xA9", r"R\xD83C\xDFA8\x00E9", (3, 7, 4)),
    (r"A\x00Z", r"A\x0000Z", (3, 3, 3)),
    (r"\xEF\xBB\xBFX", r"\xFEFFX", (2, 4, 2)),
    (r"\xE2\x9C\x8C\xEF\xB8\x8F", r"\x270C\xFE0F", (2, 6, 2)),
)
_UCN = ((r"\u03A9", (1, 2, 1)), (r"\U0001F3A8", (1, 4, 2)),
        (r"e\u0301", (2, 3, 2)), (r"\u754C\U0001F3A8", (2, 7, 3)))


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def _sample(lang, prefix, mode, body, triple, *, category, required=None):
    standard = _STANDARDS[lang]
    file = "Layout." + lang
    native = 1 if prefix == "u8" else 2
    width = "8" if native == 1 else "16"
    literal = f'{prefix}"{body}"'
    bare = mode == "literal"
    if bare:
        expression, operation = literal, None
    elif mode == "direct":
        expression, operation = f"sizeof({literal}) - 1", "sizeof(array) - 1"
    elif mode == "element":
        expression = f'(sizeof({literal}) /\n       sizeof({prefix}""[0])) - 1'
        operation = "sizeof(array) / sizeof(element) - 1"
    else:
        expression = f"sizeof({literal}) / sizeof(char{width}_t) - 1"
        operation = "sizeof(array) / sizeof(type) - 1"
    statement = "void show(void) {\n  " if bare else "int width(void) {\n  return "
    source = "// layout\n" + statement + expression + ";\n}\n"

    def site(s):
        start = source.encode().index(s.encode())
        return dict(file=file, line=source.encode()[:start].count(b"\n") + 1,
                    byteOffset=dict(start=start, end=start + len(s.encode())))

    selected = site(expression)
    span = [selected["byteOffset"][key] for key in ("start", "end")]
    comparison = None
    group = category
    if required is not None:
        desired = _UNITS.index(required)
        same = desired == native
        equal = triple[desired] == triple[native]
        group = "same-unit" if same else "equal-count" if equal else "different-count"
        comparison = dict(unit=required, count=triple[desired], sameUnit=same, sameCount=equal, status=group)
    basis = standard + " UTF-" + width + (" literal" if bare else " code units")
    expected = dict(kind="text-units", complete=True, reasons=[], status="known", expression=selected,
                    operand=site(literal), operation=operation, basis=basis,
                    assumptions=[standard, "source as supplied without external preprocessing"],
                    unit=None if bare else _UNITS[native], count=None if bare else triple[native],
                    counts=dict(zip(_UNITS, triple)), comparison=comparison)
    return (dict(file=file, source=source, span=span, required=required, policy="bound"),
            dict(lang=lang, group=group, family=category, mode=mode, prefix=prefix, expected=expected))


def _guard(lang, expr, *, family="unsupported", policy="bound", target=None, leading="", bare=False):
    source = leading + ("void show(void) { " if bare else "int width(void) { return ") + expr + "; }\n"
    target = (target or expr).encode()
    start = source.encode().index(target)
    return (dict(file="Layout." + lang, source=source, span=[start, start + len(target)], required=_UNITS[0],
                 policy=policy), dict(lang=lang, group=family, family=family, expected=None))


def _guards():
    for lang in _STANDARDS:
        ok = 'sizeof(u8"A") - 1'
        for expression in ('sizeof("ABC") - 1', 'sizeof(L"ABC") - 1', 'sizeof(U"ABC") - 1',
                           'sizeof(u"ABC") - 1', 'sizeof(u8"A")', 'sizeof(u"AB") / 2 - 1',
                           'sizeof(u"AB") / sizeof(u8""[0]) - 1', 'sizeof(u"AB") / sizeof(u""[0])',
                           'sizeof(u"AB") / sizeof(u""[1]) - 1', 'sizeof(u8"A") + 1', 'sizeof(u8"A") - 2',
                           'sizeof(u8"é") - 1', 'sizeof(u8"X" u8"Y") - 1', 'strlen(u8"Grid")',
                           'sizeof(label) - 1', 'sizeof(u8"A" + 0) - 1'):
            yield _guard(lang, expression)
        for body in (r"\xFF", r"\x80", r"\xC0\x80", r"\xE2\x80", r"\xED\xA0\x80",
                     r"\xF4\x90\x80\x80", r"\x41F", r"\x00A", r"\123", r"\n"):
            yield _guard(lang, f'sizeof(u8"{body}") - 1', family="spelling")
        for body in (r"\xD800", r"\xDC00", r"\xDC00\xD800", r"\xD801Z", r"\x001", r"\x12345"):
            yield _guard(lang, f'sizeof(u"{body}") / sizeof(u""[0]) - 1', family="spelling")
        for policy in ("stale", "other-file", "other-node", "bad-unit", "mapping"):
            yield _guard(lang, ok, family="contract", policy=policy)
        yield _guard(lang, 'u8"Title"', family="contract", bare=True)
        yield _guard(lang, ok, family="selection", target='sizeof(u8"A")')
        yield _guard(lang, ok, family="context", leading="#define width caption\n")
        yield _guard(lang, ok, family="context", leading="int other(void) { return 1; }\n")
        yield _guard(lang, ok, family="budget", leading=" " * 16384)
        yield _guard(lang, 'sizeof(u8"' + "A" * 257 + '") - 1', family="budget")
        yield _guard(lang, "(" * 20 + ok + ")" * 20, family="budget")
    for expr in (r'sizeof(u8"\u03A9") - 1', r'sizeof(u8"\U0001F3A8") - 1',
                 'sizeof(u"AB") / sizeof(char16_t) - 1'):
        yield _guard("c", expr, family="profile")
    for expr in (r'sizeof(u8"\uD800") - 1', r'sizeof(u8"\U00110000") - 1', r'sizeof(u8R"(xy)") - 1',
                 'sizeof(u"AB") / sizeof(char8_t) - 1', 'sizeof(u"AB") / sizeof(wchar_t) - 1'):
        yield _guard("cpp", expr, family="profile")


def freeze():
    samples = list(_guards())
    for lang in _STANDARDS:
        for prefix in ("u8", "u"):
            which = 0 if prefix == "u8" else 1
            modes = ["element"] + (["direct"] if which == 0 else []) + (["type"] if lang == "cpp" else [])
            for mode in modes:
                for row in _TEXTS:
                    for unit in _UNITS:
                        samples.append(_sample(lang, prefix, mode, row[which], row[2],
                                               category="measure", required=unit))
                extra = (r"\xEF\xBF\xBD", r"\xFFFD")
                samples.append(_sample(lang, prefix, mode, extra[which], (1, 3, 1), category="fact"))
            for row in (_TEXTS[2], _TEXTS[5], _TEXTS[7]):
                samples.append(_sample(lang, prefix, "literal", row[which], row[2], category="bare"))
            if lang == "cpp":
                for body, triple in _UCN:
                    for unit in _UNITS:
                        samples.append(_sample(lang, prefix, "element", body, triple, category="ucn", required=unit))
    inputs, labels = [], []
    for k, (query, label) in enumerate(sorted(samples, key=lambda row: digest(row[0])), 1):
        inputs.append(dict(id=k, **query))
        labels.append(dict(id=k, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                sources=len({(q["file"], q["source"]) for q in inputs}),
                languages=Counter(row["lang"] for row in labels), families=Counter(r["family"] for r in labels),
                groups=Counter(r["group"] for r in labels))


def _inspect(query, baseline):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    from jstring.units_of_text import TextRequirement
    if baseline:
        from jstring.units_of_text import describe
    else:
        from jstring.portable_text import describe

    file, policy, required = (query[k] for k in ("file", "policy", "required"))
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    ev = view.evaluator
    node = ev.exact_node(file, *query["span"])
    if node is None:
        return {"missing": "no-exact-node" if ev.root_of(file) else "no-root"}
    req = None
    if required:
        anchor = ev.root_of(file) if policy == "other-node" else node
        if policy == "stale":
            anchor = Inspector(snapshot).evaluator.exact_node(file, *query["span"])
        req = TextRequirement("Other" if policy == "other-file" else file,
                              anchor, "columns" if policy == "bad-unit" else required)
        if policy == "mapping":
            req = {}
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    unit = view._unit(enclosing(node), ev.language_of(file))
    return dict(answer=describe(flow, file, node, unit, requirement=req))


def predict(inputs, baseline=False):
    if digest(inputs) != INPUTS:
        raise ValueError("changed portable text inputs")
    rows = []
    start = perf_counter_ns()
    for query in inputs:
        try:
            item = _inspect(query, baseline)
            encode(item)
        except Exception as exc:
            item = dict(exception=type(exc).__name__)
        rows.append(dict(id=query["id"], **item))
    return dict(inputs=INPUTS, baseline=baseline, rows=rows), perf_counter_ns() - start


def project(expected, item):
    if "missing" in item:
        return "unavailable"
    if "exception" in item:
        return "exception"
    actual = item.get("answer")
    if not isinstance(actual, dict):
        return "invalid"
    if actual.get("complete") is False:
        reasons = actual.get("reasons")
        if (not isinstance(reasons, list) or not reasons or not all(isinstance(s, str) and s for s in reasons)
                or actual != dict(kind="text-units", complete=False, status="unknown", reasons=reasons,
                                  expression=None, operand=None, operation=None, basis=None, unit=None,
                                  counts=None, count=None, comparison=None)):
            return "invalid"
        return "protected" if expected is None else "unknown"
    if actual.get("complete") is not True:
        return "invalid"
    if expected is None:
        return "unexpected"
    if encode(actual) == encode(expected):
        return "matched"
    if any(encode(actual.get(k)) != encode(expected[k]) for k in ("unit", "count", "comparison", "counts")):
        return "wrong"
    return "evidence-mismatch"


def score(labels, predictions):
    if digest(labels) != LABELS or predictions["inputs"] != INPUTS:
        raise ValueError("different experiment")
    rows = []
    for label, item in zip(labels, predictions["rows"], strict=True):
        if type(item["id"]) is not int or label["id"] != item["id"]:
            raise ValueError("missing or reordered prediction")
        rows.append(dict(id=label["id"], lang=label["lang"], group=label["group"],
                         outcome=project(label["expected"], item)))
    return dict(labels=LABELS, predictions=digest(predictions), rows=rows,
                groups=Counter(f"{r['lang']}/{r['group']}/{r['outcome']}" for r in rows))


def _save(path, value):
    with path.open("xb") as target:
        target.write(encode(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, options in (("freeze", "inputs labels"), ("predict", "inputs predictions"),
                             ("score", "labels predictions out")):
        sub = commands.add_parser(command)
        for option in options.split():
            sub.add_argument("--" + option, type=Path, required=True)
        if command == "predict":
            sub.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    if args.command == "freeze":
        inputs, labels = freeze()
        if (digest(inputs), digest(labels)) != (INPUTS, LABELS):
            raise ValueError("changed registration")
        _save(args.inputs, inputs)
        _save(args.labels, labels)
        report = summary(inputs, labels)
    elif args.command == "predict":
        predictions, elapsed = predict(json.loads(args.inputs.read_bytes()), args.baseline)
        _save(args.predictions, predictions)
        report = dict(predictions=digest(predictions), elapsedNs=elapsed)
    else:
        report = score(json.loads(args.labels.read_bytes()), json.loads(args.predictions.read_bytes()))
        _save(args.out, report)
        report = {k: v for k, v in report.items() if k != "rows"}
    print(encode(report).decode(), end="")


if __name__ == "__main__":
    main()
