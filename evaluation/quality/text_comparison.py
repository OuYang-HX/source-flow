"""Inert title comparisons. Reference ranges are hand-labelled in native units."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from .public_python_bindings import engine_digest


POLICY = "whole-title-comparison-v1"
BASELINE = "d1fea9f2ec0d03d371e4334e47861efd8749de62875949b70eeee5071775451c"
FROZEN = "3a84d7a2ee57188ed7b3610ad2a20e9efbcdc0f17732a9650b82b1a52a5a2777"
LANGUAGES = ("python", "java", "go")
UNITS = dict(python="unicode-scalars", java="utf16-units", go="utf8-bytes")
FILES = dict(python="title.py", java="Canvas.java", go="tile.go")


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _document(lang, expression, locals_, params, imports):
    lines = "    ".join(s + "\n" for s in locals_)
    if lang == "python":
        before, after = f"# 画幅\ndef draw({params}):\n    {lines}    return ", "\n"
    elif lang == "java":
        before, after = ("// 画幅\nclass Canvas {\n  boolean draw(" + params + ") {\n    "
                         + lines + "    return "), ";\n  }\n}\n"
    else:
        before, after = ("// 画幅\npackage tiles\n" + imports + "func draw(" + params + ") bool {\n    "
                         + lines + "    return "), "\n}\n"
    head, lhs, middle, rhs, tail = expression.split("§")
    start = len(before.encode())
    left = start + len(head.encode())
    right = left + len((lhs + middle).encode())
    body = head + lhs + middle + rhs + tail
    return dict(source=before + body + after, span=[start, start + len(body.encode())],
                line=before.count("\n") + 1, left=[left, left + len(lhs.encode())],
                right=[right, right + len(rhs.encode())])


def _label(operation, left, right, match, whole, *, fold=False, exact=None):
    # Triples are full length and retained [start, end). The two booleans
    # are independently specified, never inferred from a candidate value.
    partial = False
    for size, start, stop in (left, right):
        if not 0 <= start <= stop <= size:
            raise ValueError("invalid reference range")
        partial |= start != 0 or stop != size
    if match != whole and not partial:
        raise ValueError("inconsistent full-length comparison")
    decision = "agrees" if match == whole else ("partial-match" if match else "missed-whole")
    return dict(operation=operation, left=list(left), right=list(right), match=match, fullEqual=whole,
                exactEqual=whole if exact is None else exact, coverage="partial" if partial else "full",
                caseMode="ascii-insensitive" if fold else "sensitive", decision=decision)


def _compare(lang, left, right, operation="equals"):
    a, b = "§" + left + "§", "§" + right + "§"
    if operation == "equals":
        return a + ".equals(" + b + ")" if lang == "java" else a + " == " + b
    if lang == "go":
        return "letters.Has" + operation.title() + "(" + a + ", " + b + ")"
    method = "starts" if operation == "prefix" else "ends"
    return a + "." + method + ("With" if lang == "java" else "with") + "(" + b + ")"


def _slice(lang, atom, a, b):
    if lang == "java":
        return atom + ".substring(" + str(a) + ", " + str(b) + ")"
    return atom + "[" + str(a) + ":" + str(b) + "]"


def examples():
    rows = []
    alias = 'import letters "strings"\n'

    def put(name, expression, expected=None, *, locals_=(), params="", imports=""):
        data = _document(lang, expression, locals_, params, imports)
        rows.append(dict(key=lang + "/" + name, group=group, file=FILES[lang], language=lang,
                         expected=expected, unit=UNITS[lang], **data))

    for lang, bike, ideograph in zip(LANGUAGES, (1, 2, 4), (1, 1, 3)):
        group = "title"
        for name, operation, a, b, x, y, yes, same in (
            ("identical", "equals", '"sun"', '"sun"', (3, 0, 3), (3, 0, 3), True, True),
            ("case-sensitive", "equals", '"ink"', '"INK"', (3, 0, 3), (3, 0, 3), False, False),
            ("prefix", "prefix", '"piano"', '"pia"', (5, 0, 3), (3, 0, 3), True, False),
            ("suffix", "suffix", '"light"', '"ht"', (5, 3, 5), (2, 0, 2), True, False),
            ("no-prefix", "prefix", '"piano"', '"pie"', (5, 0, 3), (3, 0, 3), False, False),
            ("no-suffix", "suffix", '"light"', '"lt"', (5, 3, 5), (2, 0, 2), False, False),
            ("full-prefix", "prefix", '"note"', '"note"', (4, 0, 4), (4, 0, 4), True, True),
            ("long-prefix", "prefix", '"note"', '"notes"', (4, 0, 4), (5, 0, 5), False, False),
            ("empty-suffix", "suffix", '"pen"', '""', (3, 3, 3), (0, 0, 0), True, False),
            ("two-empty", "prefix", '""', '""', (0, 0, 0), (0, 0, 0), True, True),
            ("bike", "prefix", '"A🚲B"', '"A🚲"', (bike + 2, 0, bike + 1), (bike + 1, 0, bike + 1),
             True, False),
            ("ideograph", "suffix", '"调色"', '"色"', (2 * ideograph, ideograph, 2 * ideograph),
             (ideograph, 0, ideograph), True, False),
            ("joined", "prefix", '("si" + "ze")', '"si"', (4, 0, 2), (2, 0, 2), True, False),
        ):
            put(name, _compare(lang, a, b, operation), _label(operation, x, y, yes, same),
                imports=alias if lang == "go" and operation != "equals" else "")

        group = "range"
        for name, a, b, x, y, yes, same in (
            ("front", '"canvas"', '"can"', (6, 0, 3), (3, 0, 3), True, False),
            ("middle", '"canvas"', '"an"', (6, 1, 3), (2, 0, 2), True, False),
            ("both", '"orange"', '"orbit"', (6, 0, 2), (5, 0, 2), True, False),
            ("different", '"blue"', '"cyan"', (4, 0, 2), (4, 1, 3), False, False),
            ("whole", '"brush"', '"brush"', (5, 0, 5), (5, 0, 5), True, True),
            ("same-both", '"glass"', '"glass"', (5, 1, 3), (5, 1, 3), True, True),
            ("missed", '"glass"', '"glass"', (5, 0, 3), (5, 1, 4), False, True),
            ("empty-parts", '"color"', '"curve"', (5, 2, 2), (5, 0, 0), True, False),
            ("middle-bike", '"x🚲y"', '"🚲"', (bike + 2, 1, bike + 1), (bike, 0, bike), True, False),
        ):
            put(name, _compare(lang, _slice(lang, a, *x[1:]), _slice(lang, b, *y[1:])),
                _label("equals", x, y, yes, same))

        group = "local"
        first, second, count, copy, length = {
            "python": ('word = "ruler"', 'mark = "ru"', "width = 2", "label = word", "len(mark)"),
            "java": ('String word = "ruler";', 'String mark = "ru";', "int width = 2;",
                     "String label = word;", "mark.length()"),
            "go": ('word := "ruler"', 'mark := "ru"', "width := 2", "label := word", "len(mark)"),
        }[lang]
        front = _label("equals", (5, 0, 2), (2, 0, 2), True, False)
        put("literal-count", _compare(lang, _slice(lang, "word", 0, "width"), "mark"), front,
            locals_=[first, second, count])
        put("copy-and-length", _compare(lang, _slice(lang, "label", 0, length), "mark"), front,
            locals_=[first, copy, second])
        put("based-on-copy", _compare(lang, "label", "mark", "prefix"),
            _label("prefix", (5, 0, 2), (2, 0, 2), True, False), locals_=[first, copy, second],
            imports=alias if lang == "go" else "")
        short = _slice(lang, "word", 0, 2)
        put("slice-copy", _compare(lang, "label", "mark"), front,
            locals_=[first, second, copy.replace("word", short)])
        put("nested", _compare(lang, _slice(lang, _slice(lang, "word", 1, 5), 1, 3), '"le"'),
            _label("equals", (5, 2, 4), (2, 0, 2), True, False), locals_=[first])

        group = "unresolved"
        param = dict(python="word", java="String word", go="word string")[lang]
        put("dynamic", _compare(lang, "word", '"r"', "prefix"), params=param,
            imports=alias if lang == "go" else "")
        put("nontext", _compare(lang, "word", "other"),
            params=dict(python="word, other", java="Object word, Object other", go="word, other int")[lang])
        put("oversize", _compare(lang, '"' + "a" * 257 + '"', '"a"'))
        put("unstable", _compare(lang, "word", '"ruler"'), locals_=[first,
            dict(python='word = "pen"', java='word = "pen";', go='word = "pen"')[lang]])

    lang = "python"
    group = "dialect"
    put("clipped", '§"mint"[-9:13]§ == §"mint"§', _label("equals", (4, 0, 4), (4, 0, 4), True, True))
    put("negative", '§"mint"[-2:]§ == §"nt"§', _label("equals", (4, 2, 4), (2, 0, 2), True, False))
    put("window-prefix", '§"mint"§.startswith(§"in"§, 1, 3)',
        _label("prefix", (4, 1, 3), (2, 0, 2), True, False))
    put("window-suffix", '§"mint"§.endswith(§"n"§, -3, -1)',
        _label("suffix", (4, 2, 3), (1, 0, 1), True, False))
    put("fold", '§"Rose".casefold()§ == §"ROSE".casefold()§',
        _label("equals", (4, 0, 4), (4, 0, 4), True, True, fold=True, exact=False))
    put("fold-part", '§"Rose".lower()§.startswith(§"RO".lower()§)',
        _label("prefix", (4, 0, 2), (2, 0, 2), True, False, fold=True))
    group = "unresolved"
    put("stride", '§"ink"[::2]§ == §"ik"§')
    put("tuple", '§"line"§.endswith(§("e","a")§)')
    put("shadow", '§"lip"[:len("la")]§ == §"li"§', params="len")
    put("fold-unknown", '§"ß".upper()§ == §"ss".upper()§')
    put("one-sided", '§"Pink".lower()§ == §"pink"§')
    put("chained", '§"x"§ == §"a"§ == "y"')
    put("bytes", '§b"mint"[:1]§ == §b"m"§')

    lang = "java"
    group = "dialect"
    put("sub-unit", '§"😀".substring(0, 1)§.equals(§"😁".substring(0, 1)§)',
        _label("equals", (2, 0, 1), (2, 0, 1), True, False))
    put("tail", '§"mint".substring(1)§.equals(§"int"§)',
        _label("equals", (4, 1, 4), (3, 0, 3), True, False))
    put("offset", '§"mint"§.startsWith(§"in"§, 1)',
        _label("prefix", (4, 1, 3), (2, 0, 2), True, False))
    put("fold", '§"tile"§.equalsIgnoreCase(§"Tile"§)',
        _label("equals", (4, 0, 4), (4, 0, 4), True, True, fold=True, exact=False))
    put("fold-region", '§"frame"§.regionMatches(true, 1, §"DRAM"§, 1, 3)',
        _label("region", (5, 1, 4), (4, 1, 4), True, False, fold=True))
    put("no-region", '§"frame"§.regionMatches(1, §"DRAM"§, 1, 3)',
        _label("region", (5, 1, 4), (4, 1, 4), False, False))
    put("whole-region", '§"dot"§.regionMatches(false, 0, §"dot"§, 0, 3)',
        _label("region", (3, 0, 3), (3, 0, 3), True, True))
    group = "unresolved"
    put("reference", '§"ink"§ == §"ink"§')
    put("out-of-range", '§"dot".substring(0, 8)§.equals(§"dot"§)')
    put("negative-region", '§"a"§.regionMatches(0, §"q"§, 0, -1)')
    put("locale", '§"ink".toUpperCase()§.equals(§"INK"§)')
    put("fold-unknown", '§"É"§.equalsIgnoreCase(§"é"§)')

    lang = "go"
    group = "dialect"
    put("sub-unit", '§"é"[:1]§ == §"ê"[:1]§', _label("equals", (2, 0, 1), (2, 0, 1), True, False))
    put("tail", '§"mint"[2:]§ == §"nt"§', _label("equals", (4, 2, 4), (2, 0, 2), True, False))
    put("standard-import", 'strings.HasSuffix(§"sand"§, §"nd"§)',
        _label("suffix", (4, 2, 4), (2, 0, 2), True, False), imports='import "strings"\n')
    put("fold", 'letters.EqualFold(§"title"§, §"Title"§)',
        _label("equals", (5, 0, 5), (5, 0, 5), True, True, fold=True, exact=False), imports=alias)
    put("fold-part", 'letters.EqualFold(§"Title"[:2]§, §"TI"§)',
        _label("equals", (5, 0, 2), (2, 0, 2), True, False, fold=True), imports=alias)
    group = "unresolved"
    put("out-of-range", '§"dot"[:9]§ == §"dot"§')
    put("foreign", 'letters.HasPrefix(§"mint"§, §"m"§)', imports='import letters "example.test/paint"\n')
    put("shadow", 'letters.HasSuffix(§"ink"§, §"k"§)',
        params="letters interface{ HasSuffix(string,string) bool }")
    put("fold-unknown", 'letters.EqualFold(§"É"§, §"é"§)', imports=alias)
    put("opaque-byte", r'§"\xff"[:1]§ == §"\xfe"§')
    return rows


def frozen():
    rows = examples()
    if (_digest(rows) != FROZEN or len(rows) != len({r["source"] for r in rows})
            or len(rows) != len({r["key"] for r in rows})):
        raise ValueError("changed or repeated example")
    return rows


def _point(row, field):
    a, b = row[field]
    return dict(file=row["file"], line=row["source"].encode().count(b"\n", 0, a) + 1,
                byteOffset=dict(start=a, end=b))


def _at(actual, expected):
    return isinstance(actual, dict) and all(_digest(actual.get(k)) == _digest(v) for k, v in expected.items())


def _baseline(view, row):
    values = {}
    for key, region in (("state", "span"), ("text_units", "span"),
                        ("text_units", "left"), ("text_units", "right")):
        result = view.at(row["file"], *row[region], facts=key)
        fact = result["facts"][key]
        if result.get("language") != row["language"] or not _at(result, _point(row, region)):
            status = "misaligned"
        elif fact.get("complete") is not True or fact.get("reasons"):
            status = "open"
        elif key == "state" and type(fact.get("value")) is bool:
            status = "true" if fact["value"] else "false"
        else:
            status = "complete"
        values[key + "/" + region] = status
    return values


def _candidate(view, row):
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.text_comparison import FullTextContract, describe
    from jstring.typed_calls import TypedCalls

    ev, file = view.evaluator, row["file"]
    node = ev.exact_node(file, *row["span"])
    unit = view._unit(enclosing(node), row["language"])
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    doc = FullTextContract(file, node)
    return dict(observation=describe(flow, file, node, unit),
                contracted=describe(flow, file, node, unit, contract=doc))


def classify(row, answer):
    raw, checked = answer["observation"], answer["contracted"]
    expected = row["expected"]
    point = _point(row, "span")
    if not _at(raw, dict(kind="text-comparison", line=point["line"], byteOffset=point["byteOffset"])):
        return "misaligned"
    if raw.get("comparison") is not None or _digest(raw) != _digest(dict(checked, comparison=None)):
        return "contract-changed-observation"
    if raw.get("complete") is False:
        if (raw.get("status") != "unknown" or not raw.get("reasons") or checked.get("comparison") is not None
                or any(raw.get(k) is not None for k in ("match", "fullEqual", "exactEqual", "left", "right",
                                                        "unit", "operation", "caseMode", "coverage"))):
            return "invalid-unknown"
        return "protected" if expected is None else "missed"
    if expected is None:
        return "overclaimed"
    if not _at(raw, dict(complete=True, reasons=[], status="known", unit=row["unit"])):
        return "invalid"
    for field in ("left", "right"):
        size, lo, hi = expected[field]
        if not _at(raw.get(field), dict(_point(row, field), length=size, start=lo, end=hi)):
            return "wrong-operand"
    if any(_digest(raw.get(k)) != _digest(v) for k, v in expected.items() if k not in ("left", "right", "decision")):
        return "wrong-fact"
    if not _at(checked.get("comparison"), dict(requirement="full-text", status=expected["decision"])):
        return "wrong-contract"
    return "matched"


def measure(baseline=False, reverse=False):
    import jstring
    rows = frozen()
    root = Path(jstring.__file__).parent
    digest = engine_digest(root)
    if baseline and digest != BASELINE:
        raise ValueError("unexpected baseline")
    inspect = _baseline if baseline else _candidate
    answers = []
    elapsed = Counter()
    for row in reversed(rows) if reverse else rows:
        item = dict(key=row["key"], language=row["language"], group=row["group"])
        for name in ("first", "repeat"):
            start = perf_counter_ns()
            try:
                if name == "first":
                    view = jstring.Inspector({row["file"]: row["source"].encode()})
                raw = inspect(view, row)
            except Exception as exc:
                item.update(grade="error", reason=type(exc).__name__)
                break
            finally:
                elapsed[name] += perf_counter_ns() - start
            if name == "first":
                item["answer"] = deepcopy(raw)
            elif _digest(raw) != _digest(item["answer"]):
                item["grade"] = "unstable"
        if "grade" not in item:
            item["grade"] = "observed" if baseline else classify(row, item["answer"])
        answers.append(item)
    if digest != engine_digest(root):
        raise ValueError("engine changed")
    answers.sort(key=lambda x: x["key"])
    measures = {}
    if baseline:
        for item in answers:
            for field, status in item.get("answer", {}).items():
                measures.setdefault(field, Counter())[status] += 1
    return dict(policy=POLICY, inputsSha256=FROZEN, baseline=baseline, engineSha256=digest,
                reverse=reverse, totals=Counter(r["grade"] for r in answers), baselineFacts=measures,
                timesMs={k: round(v / 1e6, 3) for k, v in elapsed.items()},
                rowsSha256=_digest(answers), rows=answers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "freeze":
        rows = frozen()
        result = dict(policy=POLICY, inputsSha256=FROZEN, rows=rows,
                      totals=Counter((r["expected"] or {}).get("decision", "protect") for r in rows))
    else:
        result = measure(args.mode == "baseline", args.reverse)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, sort_keys=True))


if __name__ == "__main__":
    main()
