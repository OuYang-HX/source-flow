"""Predeclared record comparisons. Construct sources and truth without parsing Java."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations, permutations, product
import json
from pathlib import Path
from time import perf_counter_ns


INPUTS = "e2c1c06fdb8a3f18c7b7dbf111357419efd5ad70db70762d1b8662c407bb9c79"
LABELS = "4b9a1577fa3945e113a0a1906bb8b97beaf758dcf925895b93bbd22d9cbde048"
FILE = "Canvas.java"
_TYPES = ("int", "char", "boolean", "short", "byte", "long")
_SAMPLE = "p.row() == q.row() && p.col() == q.col()"


def encode(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            + "\n").encode()


def digest(data):
    return sha256(encode(data)).hexdigest()


def witnesses(n, edges):
    """Enumerate two distinct symbols per component. No source is evaluated."""
    values = tuple(product((0, 1), repeat=n))
    accepts_different = rejects_equal = False
    for a in values:
        for b in values:
            accepts = all(a[i] == b[j] for i, j in edges)
            accepts_different |= accepts and a != b
            rejects_equal |= not accepts and a == b
    return accepts_different, rejects_equal


def _span(location):
    return [location["byteOffset"][key] for key in ("start", "end")]


def _drawing(types, edges, family):
    n = len(types)
    accepts_different, rejects_equal = witnesses(n, edges)
    if rejects_equal:
        status = "wrong-pairing" if len(edges) == n else None
    else:
        status = "missing-components" if accepts_different else "all-components"
    seed = digest([types, edges, family])
    inside = int(seed[0], 16) % 2
    record = "Point" + seed[:6]
    fields = ["dim" + digest([seed, i])[:5] for i in range(n)]
    assert len(set(fields)) == n
    out = bytearray("// 版式\nrecord ".encode())

    def location(start):
        return dict(file=FILE, line=out.count(b"\n", 0, start) + 1, byteOffset=dict(start=start, end=len(out)))

    def write(s):
        start = len(out)
        out.extend(s.encode())
        return location(start)

    declaration = write(record)
    marks = [dict(declaration, role="record")]
    write("(")
    for i, typ in enumerate(types):
        write((", " if i else "") + typ + " ")
        marks.append(dict(write(fields[i]), role="component", index=i + 1))
    write(") {\n" if inside else ") {}\nfinal class Frame {\n")
    write("  public static boolean same" + seed[6:12] + "(")
    for i, formal in enumerate(("oldItem", "newItem")):
        write((", final " if i else "") + record + " ")
        marks.append(dict(write(formal), role="parameter", index=i + 1))
    write(") {\n    return ")
    start = len(out)
    wrapped = int(seed[1], 16) % 2
    if wrapped:
        write("(")
    wrong = []
    for k, (i, j) in enumerate(sorted(edges, key=lambda edge: digest([seed, edge])), 1):
        if k > 1:
            write(" &\n        " if int(seed[2 + k], 16) % 2 else " &&\n        ")
        bits = int(seed[10 + k], 16)
        if bits & 1:
            write("(")
        atom = len(out)
        sites = {}
        for order, slot in enumerate((1, 0) if bits & 2 else (0, 1)):
            if order:
                write(" == ")
            index = (i, j)[slot]
            write(("oldItem", "newItem")[slot] + ".")
            sites[slot] = dict(write(fields[index]), component=index + 1)
            if not inside or not bits & (4 << slot):
                write("()")
        marks.append(dict(location(atom), role="pair", index=k, first=sites[0], second=sites[1]))
        if bits & 1:
            write(")")
        if i != j:
            wrong.append(k)
    if wrapped:
        write(")")
    selected = location(start)
    write(";\n  }\n}\n")
    query = dict(file=FILE, source=out.decode(), span=_span(selected), record=_span(declaration), contract="bound")
    expected = None
    if status:
        missing = [i + 1 for i in range(n) if not any(i == a for a, _ in edges)]
        expected = dict(complete=True, kind="record-comparison", status=status,
                        byteOffset=selected["byteOffset"], missing=missing, wrongPairs=wrong, reasons=[],
                        assumptions=["all record components required", "non-null record parameters"], evidence=marks)
    return query, dict(group=family if status else "mixed", n=n, edges=edges, expected=expected,
                       acceptsDifferent=accepts_different, rejectsEqual=rejects_equal)


def _control(group, expr=_SAMPLE, *, header="record Tile(int row, int col) {}", flags="static",
             args="Tile p, Tile q", before="", policy="bound", target=None):
    source = (header + "\nfinal class Grid { " + flags + " boolean align(" + args + ") { "
              + before + "return " + expr + "; } }\n").encode()

    def span(s):
        start = source.index(s.encode())
        return [start, start + len(s.encode())]

    return (dict(file=FILE, source=source.decode(), span=span(target or expr), record=span("Tile"),
                 contract=policy), dict(group=group, expected=None))


def _controls():
    for policy in ("absent", "mapping", "allow-subset", "nullable", "numeric-all", "numeric-null",
                   "other-file", "other-record", "other-expression", "stale-record", "stale-expression"):
        yield _control("contract", policy=policy)
    for target in ("Grid", "align", "p.row()", "p.row() == q.row()", "Tile", "return " + _SAMPLE + ";"):
        yield _control("selection", target=target)
    for expr in ("p.col() == p.row()", "q.row() == q.row()", "p.col() == q.col() && q.col() == p.col()",
                 "p.row() == q.row() && p.row() == q.col()", "p.row() == q.row() && p.col() == q.row()",
                 _SAMPLE + " && p.row() == q.col()", "p.row() == q.row() || p.col() == q.col()",
                 "p.row() != q.row()", "!(p.row() != q.row())", "p.row() + 1 == q.row()", "p == q",
                 "p.equals(q)", "p.row() == q.col", "p.row() == q.depth()", "p.row() == r.row()",
                 "p.row(3) == q.row()", "p.row() == q.row() && p != null", "p.row() == q.row() && true",
                 "p == null ? false : p.row() == q.row()", "p.row() == 7", "true", "p.row == q.row"):
        yield _control("expression", expr)
    for header in ("record Tile(int row, int row) {}", "record Tile(int row) {}",
                   "record Tile(int row, int col) {public int row() {return col;}}",
                   "record Tile(int row, int col) { Tile {row = col;} }",
                   "record Tile(int row, int col) implements Label {}",
                   "record Tile<T>(int row, int col) {}", "record Tile(double row, double col) {}",
                   "record Tile(float row, float col) {}", "record Tile(String row, String col) {}",
                   "record Tile(int[] row, int[] col) {}", "record Tile(Integer row, Integer col) {}",
                   "public record Tile(int row, int col) {}", "record Tile(int row, int col, int hashCode) {}",
                   "record Tile(int row, int col) {} class Extra {}", "package art; record Tile(int row, int col) {}",
                   "import art.*; record Tile(int row, int col) {}", "record Tile(int row, int col) {"):
        yield _control("record", header=header)
    yield _control("record", "p.row() == q.col() && p.col() == q.row()", header="record Tile(int row, long col) {}")
    for args in ("Tile p, Tile p", "Tile p, Size q", "Tile p, Tile... q", "Tile p, Tile q, int width"):
        yield _control("signature", args=args)
    for flags in ("", "static <Tile>", "static synchronized", "@Marker static"):
        yield _control("signature", flags=flags)
    for before in ("if (p == q) return true; ", "p = q; ", "Tile shadow = p; "):
        yield _control("signature", before=before)
    yield _control("budget", "(" * 70 + _SAMPLE + ")" * 70)
    yield _control("budget", header=" " * 16384 + "record Tile(int row, int col) {}")
    yield _control("budget", header="record Tile(int row, int col" + "".join(f", int f{i}" for i in range(11)) + ") {}")


def freeze():
    samples = []
    for n in (2, 3, 4):
        for k in range(1, n + 1):
            for chosen in combinations(range(n), k):
                for paired in permutations(range(n), k):
                    samples.append(_drawing(("int",) * n, tuple(zip(chosen, paired)), "injection"))
    for n in (2, 3, 4, 5):
        for shift in range(len(_TYPES)):
            types = tuple(_TYPES[(i + shift) % len(_TYPES)] for i in range(n))
            samples.append(_drawing(types, tuple((i, i) for i in range(n)), "typed"))
    samples.extend(_controls())
    inputs, labels = [], []
    for i, (query, label) in enumerate(sorted(samples, key=lambda pair: digest(pair[0])), 1):
        inputs.append(dict(id=i, **query))
        labels.append(dict(id=i, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                sources=len({q["source"] for q in inputs}), groups=Counter(row["group"] for row in labels),
                expected=Counter(row["expected"]["status"] if row["expected"] else "unknown" for row in labels),
                sites=Counter(e["role"] for row in labels for e in (row["expected"] or {}).get("evidence", [])))


def _inspect(query):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.record_comparison import RecordContract, describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    file, policy = query["file"], query["contract"]
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    ev = view.evaluator
    node = ev.exact_node(file, *query["span"])
    record = ev.exact_node(file, *query["record"])
    if node is None or record is None:
        return {"missing": "no-exact-node" if ev.root_of(file) else "no-root"}
    selection = node
    if policy == "other-expression":
        selection = record
    if policy == "other-record":
        record = node
    if policy == "stale-record":
        record = Inspector(snapshot).evaluator.exact_node(file, *query["record"])
    if policy == "stale-expression":
        selection = Inspector(snapshot).evaluator.exact_node(file, *query["span"])
    contract = RecordContract("Other.java" if policy == "other-file" else file, selection, record,
                              {"allow-subset": False, "numeric-all": 1}.get(policy, True),
                              {"nullable": False, "numeric-null": 1}.get(policy, True))
    if policy in {"mapping", "absent"}:
        contract = {} if policy == "mapping" else None
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return dict(answer=describe(flow, file, node, view._unit(enclosing(node), "java"), contract=contract))


def predict(inputs):
    if digest(inputs) != INPUTS:
        raise ValueError("changed record inputs")
    rows = []
    started = perf_counter_ns()
    for query in inputs:
        try:
            item = _inspect(query)
            encode(item)
        except Exception as exc:
            item = dict(exception=type(exc).__name__)
        rows.append(dict(id=query["id"], **item))
    return dict(inputs=INPUTS, rows=rows), perf_counter_ns() - started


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
    if any(encode(actual.get(key)) != encode(expected[key]) for key in ("status", "missing", "wrongPairs")):
        return "wrong"
    return "evidence-mismatch"


def score(labels, predictions):
    if digest(labels) != LABELS or predictions["inputs"] != INPUTS:
        raise ValueError("different experiment")
    rows = []
    for label, data in zip(labels, predictions["rows"], strict=True):
        if type(data["id"]) is not int or data["id"] != label["id"]:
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
