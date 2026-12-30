"""Source-only PostgreSQL output-label examples and SQLFluff AL08 replay."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from .public_python_bindings import engine_digest
from .public_sql_lint import FILE, _digest, _position, _save


BASELINE = "891416c0da4a4f4f472b075a941159838776bed5d409a50f730457a8bc908a6b"
FROZEN = "fb1d08f497b972ccd6bf81f01f0773b05a112a5146158fc4c10070413bd097d8"
UPSTREAM = "6a1568c550e7861919c7c0153e58584adf992639cd423a8f6864a14b2237b32e"
FILES = {
    "AL08.yml": "0c1a85eac5dfce74d524196afee4f67b85665da4e0821d22fbc25d18e00c794e",
    "LICENSE.md": "74be6306100baa19b0bada4ee1f61156223a2424cb690a5e3ea1d7301043bc64",
}
FACT = "projection_names"
MODEL = ["PostgreSQL 18 SELECT output labels", "UTF-8, 63-byte identifier limit"]


def _alias(value, label, key, glue=" AS ", clipped=False):
    return value + glue + label, value, label, "alias", key, clipped


def _column(value, key, label=None, clipped=False):
    return value, value, label or value, "column", key, clipped


def _open(value):
    return value, value, None, "unknown", None, None


def _example(group, *entries, header="SELECT ", prefix="", suffix=";", separator=", "):
    """Keys and clipping flags are hand labels, independent of the SQL grammar."""
    sql = prefix + header + separator.join(t[0] for t in entries) + suffix
    raw = sql.encode()
    start = len(prefix.encode())
    items, labels, exprs = [], {}, {}
    cursor = start + len(header.encode())
    for i, (term, value, label, via, key, clipped) in enumerate(entries, 1):
        end = cursor + len(term.encode())
        item = dict(ordinal=i, projection=_position(raw, (cursor, end)),
                    value=_position(raw, (cursor, cursor + len(value.encode()))),
                    via=via, label=None, quoted=None, truncated=clipped)
        if label is not None:
            at = cursor + term.encode().rindex(label.encode())
            item.update(label=_position(raw, (at, at + len(label.encode()))), quoted=label.startswith('"'))
            labels.setdefault(key, []).append(i)
        exprs.setdefault(value, []).append(i)
        items.append(item)
        cursor = end + len(separator.encode())
    groups = []
    for indices in labels.values():
        if len(indices) > 1:
            aliases = [i for i in indices if entries[i - 1][3] == "alias"]
            groups.append(dict(ordinals=indices, aliases=aliases,
                               sameExpressionBytes=len({entries[i - 1][1] for i in indices}) == 1))
    expressions = [ids for ids in exprs.values() if len(ids) > 1]
    complete = all(t[4] is not None for t in entries)
    expected = dict(items=items, groups=groups, expressionGroups=expressions,
                    status="duplicate" if groups else "unique" if complete else "unknown",
                    complete=complete)
    return dict(family=group, source=sql, site=_position(raw, (start, start + 6)), expected=expected)


def _protect(group, sql, token="SELECT"):
    raw = sql.encode()
    start = raw.index(token.encode())
    return dict(family=group, source=sql, site=_position(raw, (start, start + len(token.encode()))),
                expected=dict(complete=False, status="unknown", items=[], groups=[], expressionGroups=[]))


def _examples():
    a, c, u, ex = _alias, _column, _open, _example
    table = " FROM tile;"
    yield ex("explicit", a("2", "size", 1), a("5", "size", 1))
    yield ex("explicit", a("3", "Edge", 1, " "), a("5", "EDGE", 1), a("8", "edge", 1))
    yield ex("explicit", a("4", "fill", 1), a("4", "tone", 2))
    yield ex("explicit", a("2", "width", 1), a("3", "height", 2), a("8", "angle", 3))
    yield ex("explicit", a("7", "width", 1), a("7", "WIDTH", 1), header="select distinct ")
    yield ex("explicit", a("3", "weight", 1), a("4", "hue", 2), a("3", "Hue", 2),
             a("4", "WEIGHT", 1), header="SELECT ALL ")
    yield ex("explicit", a("'cyan'", "hue", 1), a("'blue'", "HUE", 1, " /* palette */ AS "))
    yield ex("explicit", a("w + h", "total", 1), a("h + w", "total", 1), suffix=table)
    yield ex("explicit", a("COUNT(*)", "total", 1), a("0", "total", 1), suffix=table)
    yield ex("explicit", a("COALESCE(w, h)", "size", 1), a("1", "offsets", 2), suffix=table)
    yield ex("inherited", c("w", 1), c("w", 1), suffix=table)
    yield ex("inherited", c("h", 1), c("H", 1), c("w", 2), suffix=table)
    yield ex("inherited", c("(w)", 1, "w"), c("w", 1), suffix=table)
    yield ex("inherited", c("a.w", 1, "w"), c("b.w", 1, "w"), suffix=" FROM tile a, tile b;")
    yield ex("inherited", c("p.w", 1, "w"), c("p.h", 2, "h"), suffix=" FROM tile p;")
    yield ex("inherited", c("art.tile.h", 1, "h"), c("h", 1), suffix=" FROM art.tile;")
    yield ex("mixed", a("w", "h", 1), c("h", 1), a("w", "H", 1), suffix=table)
    yield ex("mixed", c("x", 1), a("x", "y", 2), suffix=table)
    yield ex("mixed", c("x", 1), a("x", "x", 1), c("y", 2), a("y", "Y", 2), suffix=table)
    yield ex("mixed", c("x", 1), a("y", "z", 2), c("z", 2), c("X", 1), c("x", 1), suffix=table)
    yield ex("quoting", a("1", '"Ink"', 1), a("2", "ink", 2))
    yield ex("quoting", c('"ink"', 1), a("2", "Ink", 1), suffix=table)
    yield ex("quoting", c('p."Ink"', 1, '"Ink"'), c('"Ink"', 1), suffix=" FROM tile p;")
    yield ex("quoting", a("2", '"宽 度"', 1), a("3", '"宽 度"', 1), prefix="-- 图例\n", separator=",\n ")
    yield ex("quoting", a("1", '"a""b"', 1), a("2", '"a""b"', 1))
    yield ex("quoting", a("1", '"a,b"', 1), a("1", '"a.b"', 2))
    yield ex("quoting", a("3", '"a "', 1), a("2", "a", 2))
    yield ex("quoting", a("2", '"é"', 1), a("2", '"e\u0301"', 2))
    yield ex("quoting", a("2", '"from"', 1), a("2", '"FROM"', 2))
    yield ex("quoting", a("7", "Étage", 1), a("8", "étage", 2), a("5", '"Étage"', 1))
    yield ex("quoting", a("7", "颜色", 1), a("8", '"颜色"', 1))
    base = "q" * 63
    yield ex("clipping", a("1", base, 1), a("2", base + "t", 1, clipped=True))
    yield ex("clipping", a("1", base[:-1] + "a", 1), a("2", base[:-1] + "b", 2))
    yield ex("clipping", a("1", base.upper() + "a", 1, clipped=True),
             a("2", '"' + base + 'b"', 1, clipped=True))
    yield ex("clipping", c(base + "x", 1, clipped=True), a("5", base, 1), suffix=table)
    yield ex("clipping", a("1", '"' + "画" * 21 + '"', 1),
             a("3", '"' + "画" * 21 + '纸"', 1, clipped=True))
    for width in (61, 62):
        head = "n" * width
        yield ex("clipping", a("2", '"' + head + '画"', 1, clipped=True),
                 a("3", head, 1), a("5", '"' + head + '图"', 1, clipped=True))
    yield ex("clipping", a("2", '"' + "x" * 60 + '画"', 1), a("3", "x" * 60, 2))
    yield ex("scope", a("3", "x", 1), suffix=" FROM (SELECT 4 AS x, 5 AS x) p;")
    yield ex("scope", a("4", "x", 1), a("5", "x", 1), prefix="SELECT 3 AS x FROM (", suffix=") p;")
    yield ex("scope", c("x", 1), a("2", "y", 2), prefix="WITH p AS (SELECT 1 AS x) ", suffix=" FROM p;")
    yield ex("scope", a("1", "x", 1), prefix="WITH p AS (", suffix=") SELECT x, x FROM p;")
    yield ex("scope", a("1", "x", 1), a("2", "x", 1), prefix="SELECT 3 AS x;\n")
    yield ex("scope", a("1", "x", 1), suffix=";\nSELECT 3 AS x, 4 AS x;")
    yield ex("scope", a("(SELECT 3 AS w)", "height", 1), a("4", "w", 2))
    yield ex("partial", u("*"), suffix=table)
    yield ex("partial", u("p.*"), a("3", "size", 1), suffix=" FROM tile p;")
    yield ex("partial", a("2", "w", 1), u("*"), a("3", "W", 1), suffix=table)
    yield ex("partial", c("w", 1), u("h + 1"), c("w", 1), suffix=table)
    yield ex("partial", u("w + h"), u("w + h"), suffix=table)
    yield ex("partial", u("5"), a("1", "shade", 1))
    yield ex("partial", u("COUNT(*)"), a("1", "count", 1), suffix=table)
    yield ex("partial", u("*"), suffix=" FROM (SELECT 1 AS w) p;")
    yield _protect("wrong-site", "SELECT 1 AS tint, 2 AS tint;", "tint")
    yield _protect("wrong-site", "SELECT w, h FROM tile;", "tile")
    yield _protect("dialect", "SELECT 1 AS \x60shade\x60, 2 AS \x60shade\x60;")
    yield _protect("dialect", "SELECT 1 AS [shade], 2 AS [shade];")
    yield _protect("dialect", "SELECT 1 AS shade, 2 AS shade,;")
    yield _protect("dialect", 'SELECT 1 AS "", 2 AS "";')
    yield _protect("compound", "SELECT 1 AS u UNION ALL SELECT 2 AS u;")
    yield _protect("limit", "SELECT " + ", ".join(["w"] * 129) + table)
    yield _protect("limit", " " * 32768 + "SELECT 3 AS tint;")
    yield _protect("limit", "SELECT " + "(" * 67 + "w" + ")" * 67 + table)


def _external(directory):
    """All official examples by physical line. No YAML object loading."""
    for file, expected in FILES.items():
        if sha256((directory / file).read_bytes()).hexdigest() != expected:
            raise ValueError("unexpected SQLFluff fixture")
    records = (  # inclusive SQL lines, exclusion, manual duplicate-name line pairs
        (5, 7, None, [[2, 3]]), (11, 13, None, [[2, 3]]), (17, 19, None, [[2, 3]]),
        (23, 28, "trailing-comma", [[2, 3, 6], [4, 5]]),
        (66, 68, "snowflake", [[2, 3]]), (75, 77, None, [[2, 3]]),
        (81, 84, None, [[2, 3]]), (88, 92, None, []),
    )
    lines = (directory / "AL08.yml").read_bytes().splitlines(keepends=True)
    markers = [i + 2 for i, line in enumerate(lines) if line in (b"  fail_str: |\n", b"  pass_str: |\n")]
    if markers != [r[0] for r in records]:
        raise ValueError("missing SQLFluff label")
    for first, last, skip, groups in records:
        raw = b"".join(s[4:] for s in lines[first - 1:last])
        label = "warning" if b"fail_str" in lines[first - 2] else "silent"
        yield dict(source=raw.decode(), family="AL08-" + label, site=_position(raw, (0, 6)),
                   fixtureLines=[first, last], excluded=skip, expected=groups)


def _rows():
    rows = list(_examples())
    if len({(r["source"], r["site"]["byteOffset"]["start"]) for r in rows}) != len(rows):
        raise ValueError("duplicate teaching example")
    return rows


def inventory(fixture=None):
    rows = _rows()
    if _digest(rows) != FROZEN:
        raise ValueError("changed projection examples or labels")
    data = dict(examples=rows, labels=FROZEN)
    if fixture is not None:
        official = list(_external(fixture))
        if _digest(official) != UPSTREAM:
            raise ValueError("changed external inventory")
        data.update(official=official, upstream=UPSTREAM)
    return data


def _ask(view, site, baseline):
    from jstring.inspection import FACTS
    from jstring.structure import enclosing
    span = site["byteOffset"]
    if not baseline and FACT not in FACTS:
        from jstring.projection_names import describe
        node = view.evaluator.exact_node(FILE, **span)
        if node is None:
            return None
        unit = view._unit(enclosing(node), "sql")
        return {FACT: describe(view._ensure_flow(), FILE, node, unit)}
    report = view.at(FILE, **span, facts="syntax,sql_projection" if baseline else FACT)
    if report.get("language") != "sql" or any(report.get(k) != v for k, v in site.items()):
        return None
    return report["facts"]


def _baseline(facts):
    syntax = facts["syntax"]
    blocks = syntax.get("query", {}).get("statements", [])
    entries = blocks[0].get("projections", []) if len(blocks) == 1 else []
    names = [p.get("alias") or (p.get("name") if p.get("kind") == "field" else None) for p in entries]
    repeated = len(set(filter(None, names))) < sum(bool(n) for n in names)
    return dict(syntaxComplete=syntax["complete"], projectionComplete=facts["sql_projection"]["complete"],
                rawRepeatedName=repeated, rawAllNames=bool(entries) and all(names),
                rawNamedEntries=sum(bool(n) for n in names))


def _grade(row, facts):
    answer = facts[FACT]
    if answer.get("kind") != "projection-names" or any(
            answer.get(k) != row["site"][k] for k in ("line", "byteOffset")):
        return "misaligned"
    complete = answer.get("complete")
    reasons = answer.get("reasons")
    if (type(complete) is not bool or not isinstance(reasons, list) or bool(reasons) == complete
            or not all(isinstance(reason, str) and reason for reason in reasons)):
        return "malformed"
    if answer.get("assumptions") != (MODEL if answer.get("items") else []):
        return "wrong-model"
    expected = row["expected"]
    if "fixtureLines" in row:
        if not complete:
            return "unresolved"
        items = answer["items"]
        raw = row["source"].encode()
        # Each included item ends in an ASCII identifier on its own line.
        lines = raw.splitlines(keepends=True)
        spans, cursor = [], len(lines[0])
        for line in lines[1:3 if expected else 4]:
            before = line.rstrip(b", \n")
            final = before.split()[-1].split(b".")[-1]
            end = cursor + len(before)
            spans.append(_position(raw, (end - len(final), end)))
            cursor += len(line)
        if [p["label"] for p in items] != spans or any(
                type(i) is not int or not 1 <= i <= len(items)
                for g in answer["groups"] for i in g["ordinals"]):
            return "misaligned"
        groups = [[spans[i - 1]["line"] for i in g["ordinals"]] for g in answer["groups"]]
        if groups != expected or answer["status"] != ("duplicate" if expected else "unique"):
            return "disagree"
        return "warning" if expected else "silent"
    if any(k not in answer for k in expected):
        return "malformed"
    if _digest({k: answer[k] for k in expected}) != _digest(expected):
        if not expected["complete"] and complete:
            return "overclaim"
        if not complete and answer["status"] == "unknown" and not answer["groups"]:
            return "unresolved"
        return "wrong-evidence"
    if not expected["items"]:
        return "withheld"
    if not complete:
        return "partial-" + expected["status"]
    return expected["status"]


def _one(row, baseline):
    from jstring import Inspector
    if row.get("excluded"):
        return dict(grade="excluded-" + row["excluded"]), 0, 0
    result, cold, again = {}, 0, 0
    try:
        start = perf_counter_ns()
        view = Inspector({FILE: row["source"]})
        if view.evaluator.source_error(FILE):
            result["grade"] = "loader-rejected"
            return result, perf_counter_ns() - start, again
        answer = _ask(view, row["site"], baseline)
        cold = perf_counter_ns() - start
        start = perf_counter_ns()
        repeat = _ask(view, row["site"], baseline)
        again = perf_counter_ns() - start
        result.update(answer=answer)
        if repeat != answer:
            result.update(grade="unstable", repeat=repeat)
        elif answer is None:
            result["grade"] = "no-selection"
        elif baseline:
            result.update(grade="context", old=_baseline(answer))
        else:
            result["grade"] = _grade(row, answer)
    except Exception as exc:
        result.update(grade="error", error=type(exc).__name__)
    return result, cold, again


def run(data, baseline=False, reverse=False):
    import jstring
    from jstring.inspection import FACTS
    directory = Path(jstring.__file__).parent
    engine = engine_digest(directory)
    if baseline and engine != BASELINE:
        raise ValueError("expected pinned baseline")
    summary = dict(engine=engine, baseline=baseline, public=baseline or FACT in FACTS,
                   labels=FROZEN, reverse=reverse)
    for key in ("examples", "official"):
        if key not in data:
            continue
        rows = data[key]
        results, cold, repeat = {}, 0, 0
        for index in (reversed(range(len(rows))) if reverse else range(len(rows))):
            row = rows[index]
            item, first, again = _one(row, baseline)
            results[index] = dict(family=row["family"], **item)
            cold += first
            repeat += again
        ordered = [results[i] for i in range(len(rows))]
        summary[key] = dict(coldNs=cold, repeatNs=repeat, answers=ordered, digest=_digest(ordered),
                            grades=dict(Counter(o["grade"] for o in ordered)))
        if baseline:
            totals = Counter()
            for result in ordered:
                totals.update(result.get("old", {}))
            summary[key]["context"] = dict(totals)
    if "official" in data:
        summary["upstream"] = UPSTREAM
    if engine_digest(directory) != engine:
        raise ValueError("engine changed while replaying")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    data = inventory(args.fixture)
    if args.mode == "freeze":
        _save(args.out, data)
        return
    result = run(data, args.mode == "baseline", args.reverse)
    _save(args.out, result)
    for key in ("examples", "official"):
        if key in result:
            result[key].pop("answers")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
