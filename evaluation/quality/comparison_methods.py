"""Declared Java comparison-method pairs. Source metadata and positions only."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


FILE = "Sheet.java"
INPUTS = "5f8ae2f5550db15a012aa4d1f36728f5b7d51460d0d25bc148d0f371c4d057b8"
LABELS = "291581ef448b66b0199a5fd30fe4c6f464d545963c60d1dad474eca271505d5f"
_CLASS = "final class Canvas"
_PAIR = ("public boolean equals(Object other) { return this == other; } "
         "public int hashCode() { return 1; }")


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


# Each tuple gives a handwritten declaration with a marker before its name,
# its role (None for a different name), its arity and its contract label.
_EQ = ("public boolean #equals(Object other) { return this == other; }", "equals", 1, True)
_QUAL = ("@Override public final boolean #equals(final java.lang.Object that) { return false; }",
         "equals", 1, True)
_EQ_TEXT = ("public boolean #equals(String text) { return false; }", "equals", 1, False)
_HASH = ("public int #hashCode() { return 0; }", "hashCode", 0, True)
_HASH_ARG = ("public int #hashCode(int scale) { return scale; }", "hashCode", 1, False)
_LEFT = [[], [_EQ], [_QUAL], [_EQ_TEXT], [("public boolean #equals(SELF tile) { return false; }", "equals", 1, False)],
         [("public boolean #equals(Object a, Object b) { return a == b; }", "equals", 2, False)],
         [("public boolean #equalS(Object o) { return true; }", None, 1, False)], [_EQ_TEXT, _EQ]]
_RIGHT = [[], [_HASH], [("@java.lang.Override public int #hashCode() { return 3; }", "hashCode", 0, True)],
          [_HASH_ARG], [("public int #hashcode() { return 2; }", None, 0, False)], [_HASH_ARG, _HASH]]


def _matrix(i, j):
    seed = digest([i, j])
    name = "Panel" + seed[:10]
    source = bytearray("// 画板\nfinal class ".encode())

    def site(spelling):
        pos = len(source)
        source.extend(spelling.encode())
        return dict(file=FILE, line=source.count(b"\n") + 1, byteOffset=dict(start=pos, end=len(source)))

    evidence = [dict(site(name), role="class")]
    source.extend(b" {\n  private final int size = 3;\n")
    methods = _LEFT[i] + _RIGHT[j] + [("public int #scale(int x) { return x; }", None, 1, False)]
    for spec, role, arity, matches in sorted(methods, key=lambda r: digest([seed, r[0]])):
        head, signature = spec.replace("SELF", name).split("#")
        method, tail = signature.split("(", 1)
        source.extend(("  " + head).encode())
        marker = site(method)
        source.extend(("(" + tail + "\n").encode())
        if role:
            evidence.append(dict(marker, role=role, matches=matches, arity=arity))
    source.extend(b"}\n")
    # Independent pair labels by row and column, without parsing declarations.
    missing = []
    if i not in {1, 2, 7}:
        missing.append("equals")
    if j not in {1, 2, 5}:
        missing.append("hashCode")
    pos = evidence[0]["byteOffset"]
    query = dict(file=FILE, source=source.decode(), span=[pos["start"], pos["end"]], contract="bound")
    expected = dict(complete=True, kind="declared-comparison-methods", reasons=[], byteOffset=pos,
                    assumptions=["explicit persistent-class contract", "Java 21 direct declarations"],
                    status="missing-declaration" if missing else "both-declared",
                    missing=missing, evidence=evidence)
    return query, dict(group="pair", row=i, column=j, expected=expected)


def _guard(group, source, name="Canvas", contract="bound"):
    start = source.encode().index(name.encode())
    return (dict(file=FILE, source=source, span=[start, start + len(name.encode())], contract=contract),
            dict(group=group, expected=None))


def _controls():
    complete = _CLASS + " { " + _PAIR + " }"
    for contract in ("absent", "false", "numeric", "other-file", "other-node", "stale", "mapping"):
        yield _guard("contract", complete, contract=contract)
    yield _guard("contract", _CLASS + " implements java.io.Serializable {}", contract="absent")
    for source in ("class Canvas {}", "final class Canvas extends Base {}", _CLASS + "<Object> {}",
                   "package art; " + complete, "import other.Object; " + complete,
                   "import art.*; " + complete, complete + " final class Object {}",
                   "record Canvas(int size) {}", _CLASS + " implements Shape {}", _CLASS + " { class Layer {} }"):
        yield _guard("type", source)
    for method in (
        "public boolean equals(Object o) {return true;} public boolean equals(java.lang.Object o) {return false;}",
        "public int hashCode() {return 0;} public int hashCode() {return 1;}",
        "public long hashCode() {return 3;}", "public boolean hashCode() {return false;}",
        "public int equals(Object x) {return 0;}", "private boolean equals(Object x) {return true;}",
        "public static int hashCode() {return 0;}", "public static boolean equals(Object x) {return false;}",
        "public <Object> boolean equals(Object x) {return false;}",
        "public boolean equals(External x) {return false;}", "public boolean equals(Object... x) {return false;}",
        "public boolean equals(Object[] x) {return false;}", "public native int hashCode();",
        "public int hashCode() throws Exception {return 1;}",
        "@Override public boolean equals(String s) {return false;}",
        "public boolean equals(int x, int x) {return false;}",
        "public boolean equals(@Marker Object x) {return false;}",
    ):
        yield _guard("declaration", _CLASS + " { " + method + " }")
    for name in ("equals", "hashCode", "other", "Can"):
        yield _guard("selection", complete, name)
    yield _guard("budget", " " * 16384 + complete)
    yield _guard("budget", _CLASS + " {" + "".join(f"public int a{i}() {{return 1;}}" for i in range(33)) + "}")
    yield _guard("budget", _CLASS + " { public int hashCode(" + ",".join(f"int a{i}" for i in range(9))
                 + ") { return 3; } }")


def freeze():
    samples = [_matrix(i, j) for i in range(len(_LEFT)) for j in range(len(_RIGHT))] + list(_controls())
    inputs, labels = [], []
    for k, (query, label) in enumerate(sorted(samples, key=lambda pair: digest(pair[0])), 1):
        inputs.append(dict(id=k, **query))
        labels.append(dict(id=k, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                sources=len({q["source"] for q in inputs}), groups=Counter(row["group"] for row in labels),
                expected=Counter(row["expected"]["status"] if row["expected"] else "unknown" for row in labels),
                locations=Counter(e["role"] for row in labels for e in (row["expected"] or {}).get("evidence", [])))


def _inspect(query):
    from jstring import Inspector
    from jstring.comparison_methods import ComparisonContract, describe
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    file, policy = query["file"], query["contract"]
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    node = view.evaluator.exact_node(file, *query["span"])
    if node is None:
        return {"missing": "no-exact-node" if view.evaluator.root_of(file) else "no-root"}
    anchor = node
    if policy == "other-node":
        anchor = view.evaluator.root_of(file)
    if policy == "stale":
        anchor = Inspector(snapshot).evaluator.exact_node(file, *query["span"])
    contract = ComparisonContract("Other.java" if policy == "other-file" else file, anchor,
                                  {"false": False, "numeric": 1}.get(policy, True))
    if policy in {"mapping", "absent"}:
        contract = {} if policy == "mapping" else None
    flow = DataFlow(view.evaluator, TypedCalls(view.evaluator, unit_for=view._unit), view._unit)
    return dict(answer=describe(flow, file, node, view._unit(enclosing(node), "java"), contract=contract))


def predict(inputs):
    if digest(inputs) != INPUTS:
        raise ValueError("changed comparison inputs")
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
    if actual.get("status") != expected["status"] or actual.get("missing") != expected["missing"]:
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
