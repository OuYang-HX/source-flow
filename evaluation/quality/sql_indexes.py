"""Source-only DDL microexamples. Labels come from authored byte markers.

Freeze does not import the parser or analyzer. No database, SQL execution,
real schema, external DDL, data values or measured table sizes are involved.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns


FILE = "Panels.sql"
INPUTS = "4f77a0b461242c29857367ceb31e984e3e7690ce5dc0a967da8bce6c5e92e967"
LABELS = "0701bf45608a356cf9ce80d49d80efe8f28ab86c424609dd000665eb0bf380d4"
_MARK = re.compile(r"@(table|index|unique|on)\(([^)]+)\)")
_TABLE = "CREATE TABLE @table(panels) (width INTEGER, height INTEGER);"
_INDEX = "CREATE INDEX @index(by_width) ON @on(panels) (width);"
_BOTH = [_TABLE, _INDEX]
_DEFAULT = (100, 100, 0)


def _sample(group, statements, *, decision=None, policy=None, binding="same", schema=False, unknown=False):
    """Each marker is an authored identifier, never inferred from parsing."""
    raw = bytearray()
    selected, evidence = None, []
    for order, stmt in enumerate(statements, 1):
        if raw:
            raw.extend(b"\n")
        cursor = 0
        for match in _MARK.finditer(stmt):
            raw.extend(stmt[cursor:match.start()].encode())
            role, spelling = match.groups()
            start = len(raw)
            raw.extend(spelling.encode())
            spot = dict(file=FILE, line=raw.count(b"\n") + 1, byteOffset=dict(start=start, end=len(raw)))
            if role == "on":
                evidence[-1]["target"] = spot
            elif role == "table":
                assert selected is None
                selected = [start, len(raw)]
                evidence.append(dict(spot, role="table", statement=order))
            else:
                evidence.append(dict(spot, role="index", statement=order, unique=role == "unique"))
            cursor = match.end()
        raw.extend(stmt[cursor:].encode())
    assert selected
    query = dict(file=FILE, source=raw.decode(), span=selected, contract=policy, binding=binding)
    expected = None
    if not unknown:
        assert evidence[0]["role"] == "table" and all("target" in s for s in evidence[1:])
        assert bool(policy) == bool(decision)
        naming = "explicit schema names" if schema else "one lexical namespace"
        expected = dict(complete=True, reasons=[], kind="explicit-index-declarations",
                        assumptions=["PostgreSQL 18 identifiers", naming], count=len(evidence) - 1,
                        byteOffset=evidence[0]["byteOffset"], evidence=evidence)
        if decision:
            expected["comparison"] = decision
    return query, dict(group=group, expected=expected)


def _guard(group, statements, **kwargs):
    return _sample(group, statements, unknown=True, **kwargs)


def cases():
    # Authored outcomes per count, at the boundary and above it. Rows below
    # the boundary never cause comparison, even for an otherwise high count.
    grid = [
        ("within-limit", "within-limit", "within-limit"),
        ("over-limit", "within-limit", "within-limit"),
        ("over-limit", "over-limit", "within-limit"),
        ("over-limit", "over-limit", "over-limit"),
    ]
    steps = [_INDEX, "CREATE UNIQUE INDEX @unique(by_box) ON @on(panels) (height, width);",
             "CREATE INDEX @index(by_height) ON @on(panels) (height);"]
    for count, outcomes in enumerate(grid):
        ddl = [_TABLE] + steps[:count]
        yield _sample("count", ddl)
        for cap, outcome in enumerate(outcomes):
            for rows in (99, 100, 101):
                yield _sample("matrix", ddl, decision="below-size" if rows == 99 else outcome,
                              policy=(rows, 100, cap))

    yield _sample("order", ["CREATE TABLE labels (width INTEGER);", _TABLE,
                            "CREATE INDEX label_width ON labels (width);", steps[2], steps[0]])
    yield _sample("order", [_TABLE, "CREATE TABLE labels (width INTEGER);",
                            "CREATE INDEX label_width ON labels (width);"])
    yield _sample("order", [" \tCrEaTe  TaBlE\t@table(PaNeLs) (Width int, height text);",
                            "create\nunique index @unique(PanelSize)\nON @on(PANELS) (width);"])
    yield _sample("order", [_TABLE, "CREATE INDEX @index(a1) ON @on(panels) (width);",
                            "CREATE INDEX @index(a2) ON @on(panels) (width);"])
    yield _sample("order", [_TABLE, _INDEX.rstrip(";")])
    yield _sample("schema", ["CREATE TABLE ui.@table(panels) (width INTEGER);",
                             "CREATE TABLE paper.panels (width INTEGER);",
                             "CREATE INDEX same_name ON paper.panels (width);",
                             "CREATE INDEX @index(same_name) ON UI.@on(Panels) (width);"], schema=True)
    yield _sample("schema", ["CREATE TABLE paper.panels (width INTEGER);",
                             "CREATE TABLE ui.@table(panels) (width INTEGER);",
                             "CREATE INDEX by_width ON paper.panels (width);"], schema=True)
    yield _sample("schema", ["CREATE TABLE ui.@table(panels) (width INTEGER);",
                             "CREATE UNIQUE INDEX @unique(by_width) ON ui.@on(panels) (width);"],
                  schema=True, policy=_DEFAULT, decision="over-limit")
    yield _sample("constraints", ["CREATE TABLE @table(panels) (width INTEGER PRIMARY KEY, height TEXT UNIQUE);"])
    yield _sample("constraints", ["CREATE TABLE @table(panels) (width INTEGER NOT NULL, height TEXT UNIQUE);",
                                  _INDEX])
    yield _sample("constraints", ["CREATE TABLE @table(panels) (width INTEGER PRIMARY KEY);", _INDEX])
    # Ordinary valid declarations with less portable parser support. A miss is
    # still recorded against the authored position and direction.
    yield _sample("probe", ["-- 布局\n" + _TABLE, _INDEX])
    yield _sample("probe", [_TABLE, "/* CREATE INDEX unused ON panels (width); */\n" + _INDEX])
    yield _sample("probe", [_TABLE, "CREATE INDEX @index(by_size) ON @on(panels) (height DESC, width ASC);"])
    yield _sample("probe", ["CREATE TABLE @table(panels) (width integer, height integer, PRIMARY KEY(width));",
                            _INDEX])
    yield _sample("probe", ["CREATE TABLE @table(panels) (width BIGINT, height SMALLINT);", _INDEX])
    yield _sample("probe", ["CREATE TABLE @table(panels) (width INTEGER);", _INDEX],
                  policy=(0, 1, 0), decision="below-size")
    yield _sample("probe", _BOTH, policy=(2**53 - 1, 1, 2**53 - 1), decision="within-limit")

    for source in (
        [_INDEX, _TABLE],
        [_TABLE, "CREATE INDEX wrong ON labels (width);", "CREATE TABLE labels (width INTEGER);"],
        [_TABLE, "CREATE INDEX wrong ON labels (width);"],
        [_TABLE, "CREATE TABLE PANELS (height INTEGER);"],
        _BOTH + ["CREATE INDEX BY_WIDTH ON panels (height);"],
        _BOTH + ["CREATE TABLE by_width (height INTEGER);"],
        _BOTH + ["CREATE TABLE labels (width INTEGER);", "CREATE INDEX by_width ON labels (width);"],
        [_TABLE, "CREATE INDEX panels ON panels (width);"],
        [_TABLE, "CREATE INDEX by_width ON panels (wider);"],
        ["CREATE TABLE @table(panels) (width INTEGER, WIDTH TEXT);"],
        ["CREATE TABLE @table(panels) (width INT PRIMARY KEY, height INT PRIMARY KEY);"],
        [_TABLE, "CREATE TABLE ui.panels (width INTEGER);"],
        [_TABLE, "CREATE INDEX mixed ON ui.panels (width);"],
        ["CREATE TABLE ui.@table(panels) (width INTEGER);", _INDEX],
        ["CREATE TABLE ui.@table(panels) (width INTEGER);", "CREATE INDEX mixed ON paper.panels (width);"],
        ["CREATE TABLE ui.@table(panels) (width INTEGER);", "CREATE TABLE UI.PANELS (width INTEGER);"],
        ["CREATE TABLE drawer.ui.@table(panels) (width INTEGER);"],
        [_TABLE, 'CREATE INDEX named ON "Panels" (width);'],
        ['CREATE TABLE @table("Panels") (width INTEGER);'],
        ["CREATE TABLE @table(" + "p" * 64 + ") (width INTEGER);"],
    ):
        yield _guard("binding", source, policy=_DEFAULT)

    for source in (
        [_TABLE.replace("TABLE ", "TABLE IF NOT EXISTS "), _INDEX],
        [_TABLE, _INDEX.replace("INDEX ", "INDEX IF NOT EXISTS ")],
        [_TABLE, "CREATE TEMP TABLE labels (height INTEGER);"],
        [_TABLE, "CREATE INDEX ON panels (width);"],
        [_TABLE, "CREATE INDEX CONCURRENTLY narrow ON panels (width);"],
        [_TABLE, "CREATE INDEX by_width ON panels ((width + 1));"],
        [_TABLE, "CREATE INDEX by_width ON panels (width) WHERE width > 0;"],
        [_TABLE, "CREATE INDEX by_width ON panels USING hash (width);"],
        ["CREATE TABLE @table(panels) AS SELECT 1 AS width;"],
        ["CREATE TABLE @table(panels) (width INTEGER DEFAULT 2);"],
        ["CREATE TABLE @table(panels) (width INTEGER, CHECK (width > 0));"],
        ["CREATE TABLE @table(panels) (width INTEGER", _INDEX],
        [_TABLE, "CREATE INDEX by_width ON panels (width"],
        [_TABLE, "CREATE INDEX by_width ON panels (width,);"],
        [_TABLE, "CREATEINDEX by_width ON panels (width);"],
        [_TABLE.rstrip(";"), _INDEX],
        _BOTH + ["DROP INDEX by_width;"],
        _BOTH + ["DROP TABLE IF EXISTS panels;"],
        _BOTH + ["ALTER TABLE panels RENAME TO labels;"],
        _BOTH + ["SET search_path TO ui;"],
        _BOTH + ["EXECUTE layout_plan;"],
        _BOTH + ["DO $$ BEGIN EXECUTE 'CREATE INDEX another ON panels (height)'; END $$;"],
        _BOTH + ["SELECT 'CREATE INDEX another ON panels (width)';"],
        _BOTH + ["ROLLBACK;"],
    ):
        yield _guard("syntax", source, policy=_DEFAULT)
    for selection in (
        ["CREATE TABLE panels (@table(width) INTEGER);"],
        ["CREATE TABLE @table(ui).panels (width INTEGER);"],
        ["CREATE TABLE @table(ui.panels) (width INTEGER);"],
        ["CREATE TABLE panels (width INTEGER);", "CREATE INDEX @table(by_width) ON panels (width);"],
        ["CREATE TABLE panels (width INTEGER);", "CREATE INDEX by_width ON @table(panels) (width);"],
        ["@table(CREATE TABLE panels (width INTEGER));"],
        ["CREATE TABLE @table(pan)els (width INTEGER);"],
        ["SELECT @table(panels);"],
    ):
        yield _guard("selection", selection)
    for wrong in ("other-file", "stale", "other-node", "mapping"):
        yield _guard("contract", _BOTH, policy=_DEFAULT, binding=wrong)
    for policy in ((-1, 1, 0), (1, 0, 0), (1, 1, -1), (True, 1, 1), (1, True, 1),
                   (1, 1, False), (1.0, 1, 0), (1, 1, "2"), (2**53, 1, 0), (1, 1, 2**53)):
        yield _guard("contract", _BOTH, policy=policy)

    indexes = [f"CREATE INDEX @index(k{i}) ON @on(panels) (width);" for i in range(64)]
    yield _sample("boundary", [_TABLE] + indexes[:-1])
    yield _guard("budget", [_TABLE] + indexes)
    yield _guard("budget", [" " * 16384 + _TABLE])
    columns = [f"c{i}" for i in range(33)]
    for n, k in ((32, 16), (33, 16), (32, 17)):
        ddl = ["CREATE TABLE @table(boxes) (" + ", ".join(x + " INT" for x in columns[:n]) + ");",
               "CREATE INDEX @index(dims) ON @on(boxes) (" + ", ".join(columns[:k]) + ");"]
        if (n, k) == (32, 16):
            yield _sample("boundary", ddl)
        else:
            yield _guard("budget", ddl)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def freeze():
    inputs, labels = [], []
    for i, (sample, label) in enumerate(cases(), 1):
        inputs.append(dict(id=i, **sample))
        labels.append(dict(id=i, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                distinctSources=len({q["source"] for q in inputs}),
                groups=Counter(row["group"] for row in labels),
                expected=Counter((row["expected"] or {}).get("comparison", "count" if row["expected"] else "unknown")
                                 for row in labels))


def _inspect(query):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.sql_indexes import IndexContract, describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    file = query["file"]
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    root = view.evaluator.root_of(file)
    node = view.evaluator.exact_node(file, *query["span"])
    if not root or not node:
        return dict(missing="no-root" if not root else "no-exact-node"), 0
    bound, anchor = file, node
    mode = query["binding"]
    if mode == "other-file":
        bound = "Other.sql"
    elif mode == "stale":
        anchor = Inspector(snapshot).evaluator.exact_node(file, *query["span"])
    elif mode == "other-node":
        anchor = root
    contract = None
    if query["contract"] is not None:
        contract = IndexContract(bound, anchor, *query["contract"]) if mode != "mapping" else {}
    unit = view._unit(enclosing(node), "sql")
    flow = DataFlow(view.evaluator, TypedCalls(view.evaluator, unit_for=view._unit), view._unit)
    start = perf_counter_ns()
    answer = describe(flow, file, node, unit, contract=contract)
    return dict(parseError=root.has_error, answer=answer), perf_counter_ns() - start


def predict(inputs):
    if digest(inputs) != INPUTS:
        raise ValueError("unregistered input")
    rows, timings = [], []
    start = perf_counter_ns()
    for query in inputs:
        try:
            data, duration = _inspect(query)
            encode(data)
            if duration:
                timings.append(duration)
        except Exception as exc:
            data = dict(exception=type(exc).__name__)
        rows.append(dict(id=query["id"], **data))
    elapsed = perf_counter_ns() - start
    timings.sort()
    costs = dict(totalNs=elapsed, calls=len(timings), describeNs=sum(timings),
                 medianNs=timings[len(timings) // 2] if timings else None)
    return dict(inputs=INPUTS, rows=rows), costs


def project(expected, data):
    if "exception" in data:
        return "exception"
    if "missing" in data:
        return "unavailable"
    answer = data.get("answer")
    if not isinstance(answer, dict):
        return "invalid"
    if answer.get("complete") is False:
        reasons = answer.get("reasons")
        if (not isinstance(reasons, list) or not reasons or any(not isinstance(s, str) or not s for s in reasons)
                or answer != dict(complete=False, reasons=reasons, assumptions=[], kind="unknown", evidence=[])):
            return "invalid"
        return "protected" if expected is None else "unresolved"
    if answer.get("complete") is not True:
        return "invalid"
    if expected is None:
        return "unexpected"
    if encode(answer) == encode(expected):
        return "matched"
    if encode(answer.get("count")) != encode(expected["count"]):
        return "wrong-count"
    if encode(answer.get("comparison")) != encode(expected.get("comparison")):
        return "wrong-comparison"
    actual = answer.get("evidence")
    if isinstance(actual, list) and sorted(map(encode, actual)) == sorted(map(encode, expected["evidence"])):
        if actual != expected["evidence"]:
            return "misordered"
    if actual != expected["evidence"] or answer.get("byteOffset") != expected["byteOffset"]:
        return "misplaced"
    return "invalid"


def score(labels, answers):
    if digest(labels) != LABELS or answers.get("inputs") != INPUTS:
        raise ValueError("different experiment")
    if [row["id"] for row in answers["rows"]] != [row["id"] for row in labels]:
        raise ValueError("missing or reordered answers")
    outcomes, counts, details = Counter(), Counter(), []
    for label, data in zip(labels, answers["rows"], strict=True):
        result = project(label["expected"], data)
        outcomes[result] += 1
        counts[f"{label['group']}/{result}"] += 1
        details.append(dict(id=data["id"], group=label["group"], result=result))
    return dict(labels=LABELS, predictions=digest(answers), outcomes=outcomes, groups=counts, rows=details)


def _save(path, value):
    with path.open("xb") as target:
        target.write(encode(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd, flags in (("freeze", "inputs labels"), ("predict", "inputs predictions"),
                       ("score", "labels predictions out")):
        command = commands.add_parser(cmd)
        for flag in flags.split():
            command.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        inputs, labels = freeze()
        if (digest(inputs), digest(labels)) != (INPUTS, LABELS):
            raise ValueError("changed fixture")
        _save(args.inputs, inputs)
        _save(args.labels, labels)
        report = summary(inputs, labels)
    elif args.command == "predict":
        answers, report = predict(json.loads(args.inputs.read_bytes()))
        _save(args.predictions, answers)
    else:
        labels = json.loads(args.labels.read_bytes())
        report = score(labels, json.loads(args.predictions.read_bytes()))
        _save(args.out, report)
        report = {k: v for k, v in report.items() if k != "rows"}
    print(encode(report).decode(), end="")


if __name__ == "__main__":
    main()
