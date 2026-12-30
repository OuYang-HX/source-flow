"""Offline PostgreSQL finite-predicate checks. No drivers or SQL execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from time import perf_counter_ns

from .public_python_bindings import engine_digest


BASELINE = "de993b1ec5f046837862b3aa646e25d1dedf6e8df427a013103db44d2aaeb55a"
FROZEN = "b09b31600c40257e4056275dbc3f79ebce78154bf229eaae93c4953f7e3db614"
FILE = "Swatches.sql"
FACT = "sql_predicate"
AXIS = (-1, 0, 2, None)
PAIR = (0, None, 2)
_MARK = re.compile(r"§([a-z])\|([^§]+)§|[«»]")


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _case(group, text, axes, truth=None, clause="where"):
    # Markers for the target and the column anchors are removed independently.
    plain, anchors, ends, last = "", {}, [], 0
    for m in _MARK.finditer(text):
        plain += text[last:m.start()]
        a = len(plain.encode())
        if m[1]:
            if m[1] in anchors:
                raise ValueError("repeated source marker")
            plain += m[2]
            anchors[m[1]] = dict(start=a, end=len(plain.encode()))
        else:
            ends.append(a)
        last = m.end()
    source = plain + text[last:]
    if len(ends) != 2 or ends[0] >= ends[1] or "§" in source:
        raise ValueError("incorrect source markers")
    columns = [dict(**anchors[key], values=list(values)) for key, values in axes]
    target = dict(start=ends[0], end=ends[1])
    if truth is not None:
        points = list(product(*(c["values"] for c in columns)))
        if set(truth) - set("TFU") or not 1 <= len(truth) == len(points) <= 256:
            raise ValueError("wrong teaching table size")
    return dict(family=group, source=source, selection=target,
                columns=columns, expected=truth, clause=clause if truth is not None else None)


def _where(group, expr, truth, axes=(("x", AXIS),), *, prefix="SELECT * FROM paper WHERE "):
    return _case(group, prefix + "«" + expr + "»;", axes, truth)


# Explicit PostgreSQL truth tables. The input order is T, U, F.
_AND = dict(zip(("TT", "TU", "TF", "UT", "UU", "UF", "FT", "FU", "FF"), "TUFUUFFFF"))
_OR = dict(zip(("TT", "TU", "TF", "UT", "UU", "UF", "FT", "FU", "FF"), "TTTTUUTUF"))
_NOT = {"T": "F", "U": "U", "F": "T"}


def _exact():
    for expr, table in (
        ("§x|w§ = 0", "FTFU"), ("§x|w§ <> 0", "TFTU"), ("§x|w§ != 2", "TTFU"),
        ("§x|w§ < 0", "TFFU"), ("§x|w§ <= 0", "TTFU"), ("§x|w§ > -1", "FTTU"),
        ("§x|w§ >= +2", "FFTU"), ("§x|w§ = W", "TTTU"), ("w <> §x|W§", "FFFU"),
        ("§x|w§ IS NULL", "FFFT"), ("§x|w§ IS NOT NULL", "TTTF"),
        ("§x|w§ = NULL", "UUUU"), ("NULL <> §x|w§", "UUUU"),
        ("§x|w§ IS DISTINCT FROM NULL", "TTTF"), ("§x|w§ IS NOT DISTINCT FROM 0", "FTFF"),
        ("§x|w§ IS DISTINCT FROM 2", "TTFT"), ("§x|w§ IS NOT DISTINCT FROM W", "TTTT"),
    ):
        yield _where("comparison", expr, table)
    for expr, table in (
        ("NOT §x|w§ = 0", "TFTU"), ("NOT (w <> §x|w§)", "TTTU"),
        ("§x|w§ = 0 IS TRUE", "FTFF"), ("(§x|w§ = 0) IS NOT TRUE", "TFTT"),
        ("(§x|w§ = 0) IS FALSE", "TFTF"), ("(§x|w§ = 0) IS UNKNOWN", "FFFT"),
        ("(§x|w§ = 0) IS NOT UNKNOWN", "TTTF"), ("§x|w§ = 0 OR w <> 0", "TTTU"),
        ("§x|w§ = 0 AND FALSE", "FFFF"), ("§x|w§ = 0 OR TRUE", "TTTT"),
        ("§x|w§ IS NULL OR w >= 0", "FTTT"), ("§x|w§ = 0 OR w = 2 AND w < 1", "FTFU"),
    ):
        yield _where("logic", expr, table)
    for expr, table in (
        ("§x|w§ IN (-1, 2)", "TFTU"), ("§x|w§ NOT IN (-1, 2)", "FTFU"),
        ("§x|w§ IN (0,NULL)", "UTUU"), ("§x|w§ NOT IN (0,NULL)", "UFUU"),
        ("§x|w§ IN (NULL)", "UUUU"), ("NOT §x|w§ IN (NULL,2,2)", "UUFU"),
        ("§x|w§ BETWEEN -1 AND 0", "TTFU"), ("§x|w§ NOT BETWEEN 1 AND -1", "TTTU"),
        ("§x|w§ BETWEEN NULL AND 0", "UUFU"), ("§x|w§ NOT BETWEEN 1 AND NULL", "TTUU"),
        ("§x|w§ NOT /* shades */ IN (-1,0,2)", "FFFU"),
    ):
        yield _where("membership", expr, table)
    pairs = (("x", PAIR), ("y", PAIR))
    for expr, table in (
        ("§x|w§ = §y|h§", "TUFUUUFUT"), ("§x|w§ <> §y|h§", "FUTUUUTUF"),
        ("§x|w§ < §y|h§", "FUTUUUFUF"), ("§x|w§ IS DISTINCT FROM §y|h§", "FTTTFTTTF"),
        ("§x|w§ IN (§y|h§, NULL)", "TUUUUUUUT"), ("§x|w§ NOT IN (§y|h§, 0)", "FFFUUUTUF"),
        ("§x|w§ BETWEEN §y|h§ AND 2", "TUFUUUTUT"),
        ("§x|w§ = 0 AND §y|h§ = 0", "TUFUUFFFF"), ("§x|w§ = 0 OR §y|h§ = 0", "TTTTUUTUF"),
    ):
        yield _where("two-columns", expr, table, pairs)
    yield _where("axis-order", "§x|w§ < §y|h§", "FUFUUUTUF", tuple(reversed(pairs)))
    yield _where("axis-order", "§x|w§ = 0", "UFTF", (("x", (None, 2, 0, -2)),))
    yield _where("axis-order", "§x|w§ > 0", "U", (("x", (None,)),))
    yield _case("qualified", '-- 色样\nSELECT p.w FROM paper AS p «WHERE P.§x|W§ = w OR p.w IS NULL»;',
                (("x", AXIS),), "TTTT")
    yield _case("qualified", 'SELECT * FROM paper p WHERE «p.§x|"宽"§ IS NULL OR p."宽" = 2»;',
                (("x", AXIS),), "FFTT")
    yield _case("qualified", 'SELECT 1 FROM paper WHERE «paper.§x|"true"§ = 0»;',
                (("x", AXIS),), "FTFU")
    yield _case("qualified", 'SELECT 1 FROM paper AS p WHERE «p.§x|"W"§ = p.§y|w§»;', pairs, "TUFUUUFUT")
    yield _case("qualified", "SELECT * FROM art.paper p WHERE «P.§x|W§ = 2 -- folded\n OR w IS NULL»;",
                (("x", AXIS),), "FFTT")
    yield _case("projection", "SELECT «§x|w§ NOT IN (0,NULL)» AS fits FROM paper;",
                (("x", AXIS),), "UFUU", "select")
    yield _case("projection", "SELECT «§x|w§ IS DISTINCT FROM §y|h§» FROM paper;", pairs, "FTTTFTTTF", "select")
    yield _case("projection", "SELECT «(§x|w§ > 0 AND w IS NOT NULL)» AS marked FROM paper;",
                (("x", AXIS),), "FFTF", "select")
    yield _case("projection", "SELECT «§x|w§ <> NULL» FROM paper;",
                (("x", AXIS),), "UUUU", "select")
    xyz = tuple((key, PAIR) for key in "xyz")
    table = "".join(_OR[a + _AND[_NOT[b] + c]] for a, b, c in product("TUF", repeat=3))
    yield _where("three-columns", "§x|w§ = 0 OR NOT §y|h§ = 0 AND §z|k§ = 0", table, xyz)
    axes = tuple((key, AXIS) for key in "xyzk")
    table = "".join(_AND[_OR[a + b] + _OR[c + _NOT[d]]]
                    for a, b, c, d in product("FTFU", "TFTU", "FTTU", "TTTU"))
    yield _where("four-columns", "(§x|w§ = 0 OR §y|h§ <> 0) AND (§z|k§ > -1 OR NOT §k|v§ = v)",
                 table, axes)


def _protected():
    x = (("x", AXIS),)
    for values in ((), (0, 0), (None, None), (True,), (1.5,), ("0",), (-32768,), (32768,)):
        yield _where("invalid-domain", "§x|w§ = 1", None, (("x", values),))
    yield _case("invalid-domain", "SELECT * FROM paper WHERE «w = 1»;", ())
    yield _where("invalid-domain", "§x|w§ = 1 AND §y|h§ = 2", None,
                 (("x", tuple(range(17))), ("y", tuple(range(16)))))
    yield _where("invalid-domain", "§a|a§=1 OR §b|b§=1 OR §c|c§=1 OR §d|d§=1 OR §e|e§=1", None,
                 tuple((k, (1,)) for k in "abcde"))
    yield _where("binding", "§x|w§ = h", None)
    yield _where("binding", "§x|w§ = §y|W§", None, (("x", AXIS), ("y", AXIS)))
    yield _where("binding", "§x|w§ = 1", None, (("x", (0,)), ("x", (1,))))
    yield _where("binding", "other.§x|w§ = 0", None)
    yield _where("binding", "paper.§x|w§ = 2", None, prefix="SELECT 1 FROM paper p WHERE ")
    yield _case("binding", "SELECT §x|w§ FROM paper WHERE «w IS NULL»;", x)
    yield _case("binding", "SELECT * FROM paper AS w WHERE «§x|w§.w IS NULL»;", x)
    yield _case("binding", "SELECT * FROM paper WHERE «w = §x|1§»;", x)
    yield _case("scope", "SELECT * FROM paper WHERE «§x|w§ = 0» OR w IS NULL;", x)
    yield _case("scope", "SELECT «§x|w§ > 0» FROM paper WHERE w IS NULL;", x)
    yield _case("scope", "SELECT * FROM a, b WHERE «a.§x|w§ > 0»;", x)
    yield _case("scope", "SELECT * FROM paper WHERE «§x|w§ IN (SELECT h FROM tile)»;", x)
    yield _case("scope", "SELECT * FROM paper WHERE «§x|w§ = 0»; SELECT 1;", x)
    yield _case("scope", "SELECT * FROM (SELECT 3 AS w) p WHERE «§x|w§ = 3»;", x)
    for expression in ("§x|w§", "§x|w§ IS TRUE", "§x|w§ OR TRUE", "§x|w§ = TRUE", "§x|w§ IN (1,FALSE)",
                       "§x|w§ IS UNKNOWN", "§x|w§ BETWEEN TRUE AND 3", "§x|w§ > 1.5", "§x|w§ = '2'",
                       "§x|w§ + 1 = 2", "ABS(§x|w§) > 0", "§x|w§ = 32768"):
        yield _where("unsupported", expression, None)
    yield _where("budget", "§x|w§ IN (" + ", ".join(map(str, range(65))) + ")", None)
    yield _where("budget", "(" * 28 + "§x|w§ = 2" + ")" * 28, None)
    yield _case("budget", " " * 16384 + "SELECT * FROM paper WHERE «§x|w§ = 1»;", x)


def _rows():
    rows = [*_exact(), *_protected()]
    if len({_digest([r["source"], r["selection"], r["columns"]]) for r in rows}) != len(rows):
        raise ValueError("duplicate predicate input")
    return rows


def inventory():
    rows = _rows()
    if _digest(rows) != FROZEN:
        raise ValueError("changed SQL predicate examples or labels")
    return dict(digest=FROZEN, rows=rows)


def _site(raw, start, end):
    return dict(line=raw.count(b"\n", 0, start) + 1, byteOffset=dict(start=start, end=end))


def _expected(row):
    raw = row["source"].encode()
    body = dict(kind="sql-predicate", **_site(raw, **row["selection"]))
    table = row["expected"]
    if table is None:
        body.update(complete=False, status="unknown", verdict="unknown", columns=[], clause=None,
                    inputs=None, passed=None, counts=None)
        for name in ("true", "false", "unknown"):
            body[name + "Bits"] = body[name + "Witness"] = None
        return body
    points = list(product(*(c["values"] for c in row["columns"])))
    names = dict(T="true", F="false", U="unknown")
    verdict = "mixed" if len(set(table)) > 1 else "always-" + names[table[0]]
    columns = [dict(index=i, sort="integer", reference=_site(raw, c["start"], c["end"]), values=c["values"])
               for i, c in enumerate(row["columns"])]
    body.update(complete=True, status="exact", verdict=verdict, inputs=len(table), clause=row["clause"],
                passed=table.count("T") if row["clause"] == "where" else None, columns=columns, counts={})
    for label, name in names.items():
        body["counts"][name] = table.count(label)
        body[name + "Bits"] = "".join("1" if v == label else "0" for v in table)
        body[name + "Witness"] = list(points[table.index(label)]) if label in table else None
    return body


def _grade(row, answer):
    expected = _expected(row)
    if not isinstance(answer, dict):
        return "missing"
    if not isinstance(answer.get("reasons"), list) or not isinstance(answer.get("assumptions"), list):
        return "shape"
    if answer.get("complete") is not expected["complete"]:
        return "overclaim" if row["expected"] is None else "missed"
    if bool(answer["reasons"]) == expected["complete"] or bool(answer["assumptions"]) != expected["complete"]:
        return "model"
    if any(k not in answer for k in expected) or _digest({k: answer[k] for k in expected}) != _digest(expected):
        return "wrong-table"
    return "exact" if expected["complete"] else "withheld"


def _ask(view, row, api):
    span = row["selection"]
    if api == "module":
        from jstring.sql_predicate import SqlPredicateContract, describe
        from jstring.structure import enclosing
        node = view.evaluator.exact_node(FILE, **span)
        if not node:
            return None
        axes = tuple((view.evaluator.exact_node(FILE, c["start"], c["end"]), tuple(c["values"]))
                     for c in row["columns"])
        contract = SqlPredicateContract(FILE, node, axes)
        return describe(view._ensure_flow(), FILE, node, view._unit(enclosing(node), "sql"), contract=contract)
    if api == "baseline":
        fact = "sql_logic"
        report = view.at(FILE, **span, facts=fact)
    else:
        fact = FACT
        report = view.assess(FILE, **span, fact=fact, contract=dict(columns=row["columns"]))
    if (report.get("file") != FILE or report.get("language") != "sql"
            or report.get("byteOffset") != span or report.get("line") != _site(row["source"].encode(), **span)["line"]):
        return None
    return report["facts"][fact]


def _one(row, api):
    from jstring import Inspector
    result, first, repeat = {}, 0, 0
    try:
        start = perf_counter_ns()
        view = Inspector({FILE: row["source"]})
        if view.evaluator.source_error(FILE):
            return dict(grade="loader-rejected"), perf_counter_ns() - start, 0
        first_answer = _ask(view, row, api)
        first = perf_counter_ns() - start
        before = _digest(first_answer)
        start = perf_counter_ns()
        again = _ask(view, row, api)
        repeat = perf_counter_ns() - start
        result["answer"] = first_answer
        if before != _digest(first_answer) or before != _digest(again):
            result.update(grade="unstable", again=again)
        elif first_answer is None:
            result.update(grade="no-selection")
        elif api == "baseline":
            result.update(grade="scalar" if first_answer["complete"] else "unresolved")
        else:
            result.update(grade=_grade(row, first_answer))
    except ValueError:
        expected = api == "public" and row["family"] == "invalid-domain"
        result.update(grade="contract-rejected" if expected else "error", exception="ValueError")
    except Exception as exc:
        result.update(grade="error", exception=type(exc).__name__)
    return result, first, repeat


def run(rows, api, reverse=False):
    import jstring
    directory = Path(jstring.__file__).parent
    engine = engine_digest(directory)
    if api == "baseline" and engine != BASELINE:
        raise ValueError("unexpected SQL baseline")
    results, first, repeat = {}, 0, 0
    for i in (reversed(range(len(rows))) if reverse else range(len(rows))):
        result, elapsed, again = _one(rows[i], api)
        results[i] = dict(index=i, family=rows[i]["family"], **result)
        first += elapsed
        repeat += again
    ordered = [results[i] for i in range(len(rows))]
    if engine_digest(directory) != engine:
        raise ValueError("engine changed during measurement")
    return dict(inventory=FROZEN, engine=engine, api=api, reverse=reverse, coldNs=first, repeatNs=repeat,
                digest=_digest(ordered), counts=dict(Counter(r["grade"] for r in ordered)), answers=ordered)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "baseline", "module", "public"))
    cli.add_argument("--reverse", action="store_true")
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    data = inventory()
    report = data if args.mode == "freeze" else run(data["rows"], args.mode, args.reverse)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k not in {"answers", "rows"}}, sort_keys=True))


if __name__ == "__main__":
    main()
