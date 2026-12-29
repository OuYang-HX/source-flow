"""Frozen classroom graph labels and exact positions. No Java execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


FILE = "Layout.java"
INPUTS = "d44f1252a4c26cd08e0f37ac5d1e1eb1ba5be512dac40d5f56cf9921934761e8"
LABELS = "ecc767e5de131bbe71cb6e5493d18cd1dccee7d63e6de0d9d40fe521e2e0a70e"


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def _token(*items):
    return digest(items)[:12]


def _graph(mask):
    # Four active-edge flags followed by the three non-root marker flags.
    a, b, c, d, h, left, right = [bool(mask & (1 << bit)) for bit in range(7)]
    marks = (True, h, left, right)
    reached = (True, a, b or (a and h and c), a and h and d)
    bad = (a and not h) or (reached[2] and not left) or (reached[3] and not right)
    edges = (((1, a), (2, b)), ((2, c), (3, d)), (), ())
    names = ["Tile" + _token(mask, v) for v in range(4)]
    imported = int(_token(mask, "style"), 16) % 2
    marker = "Serializable" if imported else "java.io.Serializable"
    data = bytearray(b"import java.io.Serializable;\n" if imported else b"")
    data.extend("// 布局\n".encode())
    positions, records = {}, []

    def mark(name):
        start = len(data)
        data.extend(name.encode())
        return dict(file=FILE, line=data.count(b"\n") + 1, byteOffset=dict(start=start, end=len(data)))

    for v in sorted(range(4), key=lambda n: _token("order", mask, n)):
        data.extend(b"final class ")
        positions[v] = mark(names[v])
        if marks[v]:
            data.extend(f" implements {marker}".encode())
        data.extend(b" {\n")
        if reached[v]:
            records.append(dict(positions[v], role="class", serializable=marks[v]))
        scalar = (("int", "3", "primitive"), ("boolean", "false", "primitive"),
                  ("String", '"画"', "string"), ("java.lang.String", '"grid"', "string"))[(mask + v) % 4]
        fields = [(*scalar, "default", None)]
        for target, active in edges[v]:
            storage = ("default" if active else
                       ("transient", "static")[int(_token(mask, v, target), 16) % 2])
            fields.append((names[target], "new " + names[target] + "()", "object", storage, target))
        for i, (kind, expr, value, storage, target) in enumerate(fields):
            extra = "" if storage == "default" else storage + " "
            data.extend(f"  private {extra}final {kind} ".encode())
            field = mark("cell" + _token("field", v, i, mask))
            data.extend(f" = {expr};\n".encode())
            if reached[v] and marks[v]:
                records.append(dict(field, role="field", storage=storage, valueKind=value))
                if target is not None:
                    records[-1]["target"] = target
        data.extend(b"}\n")
    for row in records:
        if "target" in row:
            row["target"] = positions[row["target"]]
    spot = positions[0]["byteOffset"]
    query = dict(file=FILE, source=data.decode(), span=[spot["start"], spot["end"]])
    expected = dict(kind="default-serial-fields", complete=True, reasons=[], byteOffset=spot,
                    assumptions=["closed Java 21 source unit", "ordinary construction", "default serial fields"],
                    evidence=records, status="nonserializable-member" if bad else "supported-members")
    return query, dict(group="graph", mask=mask, expected=expected)


def _guard(group, source, spelling="Board", *, last=False):
    raw = source.encode()
    start = (raw.rindex if last else raw.index)(spelling.encode())
    query = dict(file=FILE, source=source, span=[start, start + len(spelling.encode())])
    return query, dict(group=group, expected=None)


def _controls():
    header = "final class Board implements java.io.Serializable"
    empty = header + " {}"
    saved = "final class Frame implements java.io.Serializable {}"
    leaf = "final class Frame {}"
    for body in ("Frame f = new Frame();", "final Frame f = null;", "final Frame f;",
                 "final Object f = new Frame();", "final Frame[] f = {};", "final Unknown f = new Unknown();",
                 "final Frame f = make();", "final Frame f = new Frame() {};", "final Frame f = new Frame(1);",
                 "final Frame f = new Frame(), g = new Frame();", "final int x = 0; final int x = 1;",
                 "final int x = 2 + 3;", "final String x = null;", "final int serialPersistentFields = 1;",
                 "private static final java.io.ObjectStreamField[] serialPersistentFields = {};",
                 "private Object writeReplace() { return null; }", "private void writeObject(Object s) {}",
                 "Board() {}", "static final class Inside {}", "final Board next = new Board();"):
        yield _guard("field-or-hook", header + " { " + body + " } " + leaf)
    one = header + " { final Frame edge = new Frame(); } "
    for source in ("final class Board {}", "class Board implements java.io.Serializable {}",
                   "final class Board extends Shape implements java.io.Serializable {}",
                   "final class Board implements java.io.Externalizable {}",
                   "final class Board implements Serializable {}",
                   "import java.io.*; final class Board implements Serializable {}",
                   "import local.Serializable; final class Board implements Serializable {}",
                   "final class Board<T> implements java.io.Serializable {}",
                   empty + " final class java {}", empty + " final class String {}",
                   empty + " final class Serializable {}", empty + " " + empty,
                   "package demo; " + empty, one + leaf + " " + saved,
                   one + "class Frame {}", one + "final class Frame extends Shape {}",
                   one + "final class Frame { final Board b = new Board(); }",
                   one + "final class Frame { transient final Board b = new Board(); }"):
        yield _guard("binding", source)
    for name in ("edge", "Frame", "Serializable", "Boa"):
        yield _guard("selection", one + leaf, name)
    yield _guard("selection", one + leaf, "Frame", last=True)
    yield _guard("budget", " " * 16384 + empty)
    yield _guard("budget", empty + "".join(f" final class Edge{i} {{}}" for i in range(32)))
    yield _guard("budget", header + " {" + "".join(f"final int x{i}=1;" for i in range(17)) + "}")


def freeze():
    pairs = [_graph(mask) for mask in range(128)] + list(_controls())
    inputs, labels = [], []
    for i, (query, label) in enumerate(sorted(pairs, key=lambda p: digest(p[0])), 1):
        inputs.append(dict(id=i, **query))
        labels.append(dict(id=i, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                sources=len({q["source"] for q in inputs}), groups=Counter(row["group"] for row in labels),
                expected=Counter(row["expected"]["status"] if row["expected"] else "unknown" for row in labels),
                locations=Counter(e["role"] for row in labels for e in (row["expected"] or {}).get("evidence", [])))


def _inspect(query):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.serial_fields import describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    file = query["file"]
    view = Inspector({file: query["source"]})
    node = view.evaluator.exact_node(file, *query["span"])
    if node is None:
        return {"missing": "no-exact-node" if view.evaluator.root_of(file) else "no-root"}
    flow = DataFlow(view.evaluator, TypedCalls(view.evaluator, unit_for=view._unit), view._unit)
    return dict(answer=describe(flow, file, node, view._unit(enclosing(node), "java")))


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
        group = expected["status"] if expected else label["group"]
        rows.append(dict(id=label["id"], group=group, outcome=project(expected, data)))
    return dict(labels=LABELS, predictions=digest(predictions), rows=rows,
                groups=Counter(f"{r['group']}/{r['outcome']}" for r in rows))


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
