"""Frozen SQLite expression and row labels. No database or SQL execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


# Matrices are hand labels, indexed by left operand (row) and right (column).
# Use numeric 0/1 for SQL comparisons, not host-language booleans.
_TRUTH = ("FALSE", "TRUE", "NULL")
_LOGIC = {
    "AND": ((0, 0, 0), (0, 1, None), (0, None, None)),
    "OR": ((0, 1, None), (1, 1, 1), (None, 1, None)),
}
_NUMERIC = ("0", "2", "NULL")
_COMPARE = {
    "=": ((1, 0, None), (0, 1, None), (None, None, None)),
    "!=": ((0, 1, None), (1, 0, None), (None, None, None)),
    "<": ((0, 1, None), (0, 0, None), (None, None, None)),
    "<=": ((1, 1, None), (0, 1, None), (None, None, None)),
    ">": ((0, 0, None), (1, 0, None), (None, None, None)),
    ">=": ((1, 0, None), (1, 1, None), (None, None, None)),
}
_IDENTITY = {
    "IS": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "IS NOT": ((0, 1, 1), (1, 0, 1), (1, 1, 0)),
}


def _matrix(operators, left, right):
    for op, rows in operators.items():
        for a, row in zip(left, rows, strict=True):
            for b, label in zip(right, row, strict=True):
                yield f"{a} {op} {b}", label


def _query(group, expr, value=None, *, tail="", truth="absent"):
    source = f"SELECT {expr}{tail};"
    expected = None
    if group not in {"control", "grammar"}:
        if truth in {"false", "null"}:
            expected = dict(rowCount=0, kind="no-row", filterTruth=truth)
        else:
            expected = dict(rowCount=1, kind="integer" if value is not None else "null",
                            filterTruth=truth, value=value)
    return dict(group=group, query=[source, 7, 7 + len(expr.encode())], expected=expected)


def cases():
    for expr, label in _matrix(_LOGIC, _TRUTH, _TRUTH):
        yield _query("logic", expr, label)
        # The same truth value controls either an integer or a NULL projection.
        for projection, value, seed in (("17", 17, "3"), ("NULL", None, "NULL")):
            yield _query("filter", projection, value, tail=f" FROM (SELECT {seed}) WHERE {expr}",
                         truth={0: "false", 1: "true", None: "null"}[label])
    for expr, label in (("NOT TRUE", 0), ("NOT FALSE", 1), ("NOT NULL", None), ("NOT -4", 0),
                        ("0 AND NULL", 0), ("NULL OR -3", 1), ("3 AND -2", 1),
                        ("NULL OR 1 AND 0", None), ("(NULL OR 1) AND 0", 0),
                        ("NOT (0 = 2)", 1), ("(NOT 0) = 2", 0)):
        yield _query("logic", expr, label)
    for expr, label in _matrix(_COMPARE, _NUMERIC, _NUMERIC):
        yield _query("comparison", expr, label)
    for expr, label in _matrix(_IDENTITY, _NUMERIC, _TRUTH):
        yield _query("identity", expr, label)
    for expr, label in (("2 = TRUE", 0), ("NULL <> 0", None), ("-3 <> 2", 1),
                        ("(7 / 0) IS NULL", 1), ("(NULL = NULL) IS NOT NULL", 0)):
        yield _query("comparison", expr, label)
    for expr, label in (
        ("CASE WHEN NULL THEN 3 END", None), ("CASE WHEN 0 THEN 3 ELSE 4 END", 4),
        ("CASE WHEN NULL THEN 3 WHEN -5 THEN 4 ELSE 7 END", 4),
        ("CASE WHEN 1 THEN NULL WHEN 1 THEN 9 ELSE 5 END", None),
        ("CASE WHEN 0 THEN 2 WHEN 1 THEN 6 WHEN 1 THEN 8 END", 6),
        ("CASE WHEN 2 = NULL THEN 2 ELSE 3 END", 3),
        ("CASE WHEN (4 / 0) IS NULL THEN 8 END", 8),
        ("CASE WHEN 2 THEN CASE 3 WHEN 3 THEN 7 END ELSE 1 END", 7),
        ("CASE 2 WHEN 1 THEN 4 WHEN 2 THEN 7 ELSE 8 END", 7),
        ("CASE NULL WHEN NULL THEN 1 ELSE 9 END", 9),
        ("CASE NULL WHEN NULL THEN 1 END", None),
        ("CASE TRUE WHEN 1 THEN 0 END", 0),
        ("CASE 2 WHEN TRUE THEN 1 ELSE 0 END", 0),
        ("CASE 0 WHEN NULL THEN 1 WHEN 0 THEN NULL ELSE 3 END", None),
    ):
        yield _query("case", expr, label)
    for expr, label in (
        ("NULL", None), ("FALSE", 0), ("TRUE", 1), ("-9", -9),
        ("-7 / 3", -2), ("7 / -3", -2), ("-7 / -3", 2), ("2 / 3", 0),
        ("-7 % 3", -1), ("7 % -3", 1), ("-7 % -3", -1), ("6 % 3", 0),
        ("5 / 0", None), ("5 % 0", None), ("0 / 0", None), ("8 / (3 - 3)", None),
        ("NULL + 4", None), ("9 - NULL", None), ("NULL * 0", None),
        ("NULL / 7", None), ("7 % NULL", None), ("-NULL", None),
        ("1 + 2 * 3", 7), ("(1 + 2) * 3", 9), ("12 - 4 - 1", 7),
        ("1 + 2 * 3 = 7 AND 5 < 6", 1), ("-(1 + 3)", -4),
        ("9007199254740990 + 1", 9007199254740991),
    ):
        yield _query("arithmetic", expr, label)
    for seed, predicate, truth in (
        ("0", "NULL", "null"), ("2", "FALSE", "false"), ("-3", "TRUE", "true"),
        ("3 + 4", "-2", "true"), ("NULL", "NULL = NULL", "null"),
        ("TRUE", "NULL IS NULL", "true"), ("8 / 0", "NULL IS NOT NULL", "false"),
        ("11", "CASE WHEN NULL THEN 2 ELSE 0 END", "false"),
        ("11", "3 / 0", "null"), ("0", "NOT (3 = 4)", "true"),
    ):
        yield _query("filter", "7 / 2", 3, tail=f" FROM (SELECT {seed}) WHERE {predicate}", truth=truth)
    for expr in ("width", "1.5", "'3' + 1", "CAST(1 AS INTEGER)", "count(1)", "coalesce(NULL, 4)",
                 "0 AND missing", "CASE WHEN 1 THEN 3 ELSE missing END", "TRUE OR (1.5 > 0)",
                 "NOT 0 = 2", "9007199254740991 + 1", "9223372036854775807",
                 "1 IN (1, NULL)", "(" * 30 + "2" + ")" * 30):
        yield _query("control", expr)
    for tail in (", 2", " UNION ALL SELECT 4", " FROM (SELECT 1, 2)",
                 " FROM (SELECT 2) LIMIT 0", " FROM (SELECT 3) WHERE flag",
                 " FROM (SELECT TRUE AS TRUE) WHERE TRUE",
                 " FROM (SELECT 2) GROUP BY 1", " FROM (SELECT 2) ORDER BY 1",
                 " FROM (SELECT 1) WHERE NOT 0 = 2", " FROM (SELECT 3.5) WHERE TRUE"):
        yield _query("control", "7", tail=tail)
    # Valid SQLite shapes rejected before an exact syntax node is available.
    for expr, tail in (("7", " WHERE NULL"), ("3", " WHERE 1=1"), ("2 == 2", "")):
        yield _query("grammar", expr, tail=tail)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _measure(mode, queries):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if mode == "logic":
        from jstring.sql_logic import describe

    def ask():
        if mode == "baseline":
            return flow.describe("state", file, node, unit)
        return describe(flow, file, node, unit)

    file = "math.sql"
    answers, cold, warm = [], 0, 0
    for source, start, end in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        if ev.source_error(file) == "sql parse error":
            answers.append("grammar")
            continue
        node = ev.exact_node(file, start, end)
        if not node or node.byte_range != (start, end) or ev.root_of(file).has_error:
            raise ValueError("invalid SQL selection")
        unit = view._unit(enclosing(node), "sql")
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
        answer = ask()
        t1 = perf_counter_ns()
        repeat = ask()
        t2 = perf_counter_ns()
        cold += t1 - t0
        warm += t2 - t1
        if answer != repeat:
            raise ValueError("unstable answer")
        if mode == "logic":
            if answer["complete"]:
                sites = {site["role"]: site["byteOffset"] for site in answer["evidence"]}
                if sites.get("projection") != dict(start=start, end=end) or "statement" not in sites:
                    raise ValueError("incorrect projection evidence")
                if answer["filterTruth"] != "absent" and not {"input", "filter"} <= sites.keys():
                    raise ValueError("missing filter evidence")
                if answer["reasons"] or type(answer.get("value")) not in {int, type(None)}:
                    raise ValueError("invalid SQL value or reasons")
                answer = {k: v for k, v in answer.items() if k not in {"complete", "evidence", "reasons"}}
            else:
                if not answer["reasons"] or answer["kind"] != "unknown" or {"value", "rowCount"} & answer.keys():
                    raise ValueError("unexplained or partial prediction")
                answer = None
        answers.append(answer)
    return answers, cold, warm


def run(mode, rows):
    queries = [r["query"] for r in rows]
    if len({_digest(q) for q in queries}) != len(queries):
        raise ValueError("duplicate query")
    answers, cold, warm = _measure(mode, queries)
    scores = {}
    for row, answer in zip(rows, answers, strict=True):
        group, expected = row["group"], row["expected"]
        if (group == "grammar") != (answer == "grammar"):
            raise ValueError("unexpected parser availability")
        groups = (group,) if expected is None else (group, "labelled", expected["kind"])
        for key in groups:
            count = scores.setdefault(key, Counter())
            count["queries"] += 1
            if group == "grammar":
                count["unparsed"] += 1
            elif mode == "baseline":
                if answer["complete"] and "value" in answer:
                    count["scalar"] += 1
                    if expected and expected["rowCount"] == 1:
                        actual = answer["value"]
                        if type(actual) is bool:
                            actual = int(actual)
                        if type(actual) is type(expected["value"]) and actual == expected["value"]:
                            count["matchingValue"] += 1
                        else:
                            count["differentValue"] += 1
                else:
                    count["unknown"] += 1
            elif answer is None:
                count["unknown"] += 1
            elif expected is None:
                count["answered"] += 1
            else:
                count["correctFact" if _digest(answer) == _digest(expected) else "wrongFact"] += 1
    return dict(schema=1, mode=mode, inputSha256=_digest(queries), oracleSha256=_digest(rows),
                predictionSha256=_digest(answers), scores=scores, answers=answers, coldNs=cold, warmNs=warm)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=("freeze", "baseline", "logic"), required=True)
    cli.add_argument("--cases", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    frozen = list(cases())
    if args.mode == "freeze":
        with args.cases.open("x", encoding="utf-8") as stream:
            json.dump(frozen, stream, sort_keys=True)
        print(_digest(frozen))
        return
    if args.out is None:
        cli.error("measurement requires --out")
    rows = json.loads(args.cases.read_text(encoding="utf-8"))
    if _digest(rows) != _digest(frozen):
        raise ValueError("frozen input changed")
    report = run(args.mode, rows)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps(report["scores"], sort_keys=True))


if __name__ == "__main__":
    main()
