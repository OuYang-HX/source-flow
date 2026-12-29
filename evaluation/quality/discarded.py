"""Independent source fixtures for reachable discarded and returned values.

No execution of the snippets. Registration computes UTF-8 positions from
handwritten markers and uses independent finite Boolean path labels.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns


FILES = dict(python="Page.py", javascript="Page.js", typescript="Page.ts", tsx="Page.tsx", arkts="Page.ets")
INPUTS = "8e3255a5fa07bb326b1c2d709a663c4c99e1f166ce35d578bbe255225bba9258"
LABELS = "a0a084ea0362701d1872ea60851263bbb0480a2a1a5f13d6f7d412f008636430"
_POINTS = re.compile(r"@([a-z]+)\{([^{}]+)\}")


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def _case(lang, group, source, status=None):
    raw = bytearray()
    cursor = 0
    evidence, selected = [], None
    for match in _POINTS.finditer(source):
        raw.extend(source[cursor:match.start()].encode())
        role, content = match.groups()
        start = len(raw)
        raw.extend(content.encode())
        if role == "pick":
            assert selected is None
            selected = [start, len(raw)]
            role = status
        evidence.append(dict(file=FILES[lang], role=role, line=raw.count(b"\n") + 1,
                             byteOffset=dict(start=start, end=len(raw))))
        cursor = match.end()
    raw.extend(source[cursor:].encode())
    assert selected
    expected = None
    if status:
        assert evidence[-1]["role"] == status
        expected = dict(complete=True, kind="pure-expression", status=status, reasons=[], reachable=True,
                        normal=True, sideEffects=False, assumptions=["ordinary function entry", "standard scalar semantics"],
                        byteOffset=evidence[-1]["byteOffset"], evidence=evidence)
    return (dict(file=FILES[lang], source=raw.decode(), span=selected),
            dict(language=lang, group=group, expected=expected))


def _function(lang, body):
    lines = "\n".join("    " + line for line in body.splitlines())
    if lang == "python":
        return "# 版面\ndef @entry{layout}():\n" + lines + "\n"
    annotation = ": boolean" if lang == "arkts" else ""
    return "// 版面\nfunction @entry{layout}()" + annotation + " {\n" + lines + "\n}\n"


def _choice(lang, test, left, right):
    return (f"{left} if {test} else {right}" if lang == "python" else f"{test} ? {left} : {right}")


def _language(lang):
    py, ark = lang == "python", lang == "arkts"
    yes, no, end = ("True", "False", "") if py else ("true", "false", ";")
    conjunction, disjunction = ("and", "or") if py else ("&&", "||")
    tail = "\nreturn " + no + end
    assign = "" if py else "const "

    def item(group, body, status=None):
        return _case(lang, group, _function(lang, body), status)

    def pair(group, expr, prefix=""):
        yield item(group, prefix + "@pick{" + expr + "}" + end + tail, "discarded")
        yield item(group, prefix + "return @pick{" + expr + "}" + end, "returned")

    for a in (yes, no):
        for b in (yes, no):
            for op in (conjunction, disjunction):
                yield from pair("logic", f"{a} {op} {b}")
            for c in (yes, no):
                yield from pair("choice", _choice(lang, a, b, c))
    for expr in ("2 < 4", "(6 >= 8)", "not False" if py else "!false"):
        yield from pair("scalar", expr)
    if not ark:
        for expr in ("1", "(7 + 2) * 3", "-4 + 6", "8 % 3", "1 <= 2", "6 // 2" if py else "6 / 2",
                     "4 == 3" if py else "4 === 3", _choice(lang, no, "1 / 0", "5")):
            yield from pair("scalar", expr)
        prefix = (assign + "@binding{height} = 3" + end + "\n" +
                  assign + "@binding{stride} = height + 2" + end + "\n")
        yield from pair("local", "height * stride", prefix)
        yield from pair("local", "stride < height", prefix)
    prefix = assign + "@binding{small} = 2 < 4" + end + "\n"
    yield from pair("local", "small " + disjunction + " " + no, prefix)
    yield from pair("prior", no, "@prior{1 < 2}" + end + "\n")

    # Four independent entry routes. Each selected arm has a matching
    # statement to keep the Python suite nonempty if the expression is removed.
    for value, taken in ((yes, True), (no, False)):
        for select_then in (True, False):
            picked = "@pick{2 < 4}" + end
            returned = "return " + no + end
            then = [picked, returned] if select_then else [returned]
            otherwise = [returned] if select_then else [picked, returned]
            if py:
                body = ("if @test{" + value + "}:\n    " + "\n    ".join(then)
                        + "\nelse:\n    " + "\n    ".join(otherwise))
            else:
                body = ("if @test{(" + value + ")} {\n    " + "\n    ".join(then)
                        + "\n} else {\n    " + "\n    ".join(otherwise) + "\n}")
            yield item("branch", body, "discarded" if taken == select_then else None)
        if py:
            body = "if @test{" + value + "}:\n    return True\n"
        else:
            body = "if @test{(" + value + ")} { return true; }\n"
        yield item("early-return", body + "@pick{1 < 2}" + end + tail, None if taken else "discarded")
        prior = "small" if taken else ("not small" if py else "!small")
        if py:
            body = "if @test{" + prior + "}:\n    return @pick{small}\n"
        else:
            body = "if @test{(" + prior + ")} { return @pick{small}; }\n"
        yield item("local-branch", prefix + body + "return " + no + end, "returned" if taken else None)

    for expr in ("unknown", "draw()", "panel.size", "width + 1", "panel[0]", "1 / 0", "3 % 0",
                 "draw() " + conjunction + " " + no, no + " " + conjunction + " draw()",
                 _choice(lang, yes, no, "draw()"), "'message'", "1.25", "2 ** 5", "[1, 2]"):
        yield item("operand-control", "@pick{" + expr + "}" + end + tail)
    yield item("selection", "@pick{1} < 2" + end + tail)
    yield item("selection", "return (@pick{1 < 2})" + end)
    yield item("selection", "@pick{return True}" if py else "@pick{1 < 2;}" + tail)
    yield item("prefix-control", "return " + yes + end + "\n@pick{1 < 2}" + end + tail)
    yield item("prefix-control", "draw()" + end + "\n@pick{1 < 2}" + end + tail)
    yield item("prefix-control", "@pick{1 < 2}" + end + "\n'use strict'" + end + tail)
    yield item("prefix-control", "'use strict'" + end + "\n@pick{1 < 2}" + end + tail)
    yield item("prefix-control", assign + "small = small" + end + "\n@pick{small}" + end + tail)
    yield _case(lang, "context", "@pick{1 < 2}" + end)
    yield item("budget", "@pick{" + "(" * 25 + yes + ")" * 25 + "}" + end + tail)
    yield item("budget", ("1 < 2" + end + "\n") * 49 + "@pick{" + no + "}" + end + tail)
    yield _case(lang, "budget", "\n" * 8192 + _function(lang, "@pick{1 < 2}" + end + tail))
    if py:
        for body in ("@pick{1 + 2}", "if True:\n    @pick{1 < 2}\nreturn True",
                     "@pick{'description'}\nreturn True", "yield True\n@pick{1 < 2}\nreturn False",
                     "size = 1\nsize = 2\n@pick{size}\nreturn True",
                     "if False:\n    yield 1\n@pick{True}\nreturn True"):
            yield item("context", body)
        yield _case(lang, "context", "def f(width):\n    @pick{width + 1}\n    return 0\n")
    else:
        for body in ("@pick{'use strict'};" + tail, "@pick{1 < 2}\nreturn true;",
                     "if (true) @pick{1 < 2};" + tail, "let n = 1;\n@pick{n};" + tail,
                     "const n = 1;\n@pick{n++};" + tail):
            yield item("context", body)
        yield _case(lang, "context", "const draw = () => @pick{1 < 2};")
        yield _case(lang, "context", "function f(width) { @pick{width + 1}; return 0; }")


def freeze():
    samples = [item for lang in FILES for item in _language(lang)]
    inputs, labels = [], []
    for i, (query, label) in enumerate(sorted(samples, key=lambda x: digest(x[0])), 1):
        inputs.append(dict(id=i, **query))
        labels.append(dict(id=i, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                distinct=len({digest([q["file"], q["source"], q["span"]]) for q in inputs}),
                sources=len({q["source"] for q in inputs}),
                groups=Counter(row["group"] for row in labels),
                labelsByLanguage=Counter(row["language"] + "/" + (row["expected"] or {}).get("status", "unknown")
                                         for row in labels))


def _inspect(query):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.discarded import describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    file = query["file"]
    view = Inspector({file: query["source"]})
    ev = view.evaluator
    node = ev.exact_node(file, *query["span"])
    if node is None:
        return {"missing": "no-exact-node" if ev.root_of(file) else "no-root"}
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    unit = view._unit(enclosing(node), ev.language_of(file))
    return dict(answer=describe(flow, file, node, unit))


def predict(inputs):
    if digest(inputs) != INPUTS:
        raise ValueError("changed inputs")
    rows = []
    start = perf_counter_ns()
    for query in inputs:
        try:
            item = _inspect(query)
            encode(item)
        except Exception as exc:
            item = dict(exception=type(exc).__name__)
        rows.append(dict(id=query["id"], **item))
    return dict(inputs=INPUTS, rows=rows), perf_counter_ns() - start


def project(expected, data):
    if "missing" in data:
        return "unavailable"
    if "exception" in data:
        return "exception"
    actual = data.get("answer")
    if not isinstance(actual, dict):
        return "invalid"
    if actual.get("complete") is False:
        reasons = actual.get("reasons")
        if (not isinstance(reasons, list) or not reasons or not all(isinstance(s, str) and s for s in reasons)
                or actual != dict(complete=False, reasons=reasons, assumptions=[], kind="unknown", evidence=[])):
            return "invalid"
        return "protected" if expected is None else "unknown"
    if actual.get("complete") is not True:
        return "invalid"
    if expected is None:
        return "unexpected"
    if encode(actual) == encode(expected):
        return "matched"
    if actual.get("status") != expected["status"]:
        return "wrong"
    return "evidence-mismatch"


def score(labels, predictions):
    if digest(labels) != LABELS or predictions["inputs"] != INPUTS:
        raise ValueError("different experiment")
    rows = []
    for label, data in zip(labels, predictions["rows"], strict=True):
        if data["id"] != label["id"]:
            raise ValueError("missing or reordered prediction")
        expected = label["expected"]
        rows.append(dict(id=label["id"], language=label["language"], group=label["group"],
                         status=expected["status"] if expected else "control", outcome=project(expected, data)))
    return dict(labels=LABELS, predictions=digest(predictions), rows=rows,
                groups=Counter(f"{r['language']}/{r['status']}/{r['outcome']}" for r in rows))


def _save(path, value):
    with path.open("xb") as target:
        target.write(encode(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, options in (("freeze", "inputs labels"), ("predict", "inputs predictions"),
                             ("score", "labels predictions out")):
        command = commands.add_parser(command)
        for option in options.split():
            command.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        inputs, labels = freeze()
        if (digest(inputs), digest(labels)) != (INPUTS, LABELS):
            raise ValueError("changed registration")
        _save(args.inputs, inputs)
        _save(args.labels, labels)
        report = summary(inputs, labels)
    elif args.command == "predict":
        predictions, elapsed = predict(json.loads(args.inputs.read_bytes()))
        _save(args.predictions, predictions)
        report = dict(predictions=digest(predictions), elapsedNs=elapsed)
    else:
        report = score(json.loads(args.labels.read_bytes()), json.loads(args.predictions.read_bytes()))
        _save(args.out, report)
        report = {k: v for k, v in report.items() if k != "rows"}
    print(encode(report).decode(), end="")


if __name__ == "__main__":
    main()
