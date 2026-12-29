"""Blind PostgreSQL projection references. Construct spans, never execute SQL."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import json
from time import perf_counter_ns

from .public_sql_lint import FILE, _at, _check, _digest, _encode, _position, _save


POLICY = "postgresql-17-projection-links-v1"
FROZEN = {
    "original": "5c5188a95ed08d48c7cbca3d716b71d45d567d3e7019003d793b97b987b815fe",
    "explicit": "753af359c808cfd22e2459339965724826722454c23d0841dd5ed5c713216b7e",
}
BLIND = {
    "original": "c82aa45d704b0e206ce48f16991dfb6f00eef86f78f65ff47f437365b4acca4a",
    "explicit": "cdddff272d5fbc15673432448feb716d9586b61058e2f5413cdf77e5899b853e",
}
BASELINE = "cbb96f6c1448ea61af6ec2ad942f0f78c87ce5c91b613538a0f19a93dd72bdb0"
OLD = ("syntax", "sql_logic")
NEW = "sql_projection"


def examples(*, explicit=False):
    """Target numbers are authored, independent of syntax trees and candidate answers."""
    examples = []

    def put(key, terms, clause, items, source="¶", *, prefix="", suffix=""):
        # A second, separately counted cohort adds a one-row source to
        # every source-free SELECT with a GROUP BY or ORDER BY clause.
        if explicit and "¶" not in source + prefix + suffix:
            return
        added = " FROM (SELECT 1 AS seed_number) AS anchor_row" if explicit else ""
        source, prefix, suffix = (s.replace("¶", added) for s in (source, prefix, suffix))
        text = prefix + "SELECT "
        regions = []
        for term in terms:
            if regions:
                text += ",\n       "
            start = len(text.encode())
            text += term
            regions.append([start, len(text.encode())])
        text += source + "\n" + clause.upper() + " BY "
        labels = []
        for annotated, ref in items:
            if labels:
                text += ", "
            before, token, after = annotated.split("§")
            text += before
            start = len(text.encode())
            text += token
            span = [start, len(text.encode())]
            text += after
            via = "ordinal" if token.isdecimal() else "alias"
            if type(ref) is int:
                _check(1 <= ref <= len(regions), "invalid hand-labelled index")
                if via == "ordinal":
                    _check(int(token) == ref, "inconsistent ordinal")
                expected = dict(clause=clause, via=via, ordinal=ref,
                                projection=_position(text.encode(), regions[ref - 1]))
                guard = None
            else:
                expected, guard = None, ref
            labels.append(dict(span=span, expected=expected, guard=guard))
        text += suffix + ";\n"
        examples.append(dict(key=key, group=group, clause=clause, sql=text, labels=labels))

    # Query sets use valid, already named projection terms whenever a target
    # is asserted. Presentation suffixes belong outside the selected token.
    art = "\nFROM (SELECT 3 AS ink, 7 AS pad, 8 AS gap) AS p"
    dims = ["p.ink AS tone", "p.pad + 2 AS width", "p.gap AS notch"]
    group = "ordinal"
    put("order-scrambled", dims, "order", [("§2§ DESC NULLS LAST", 2), ("§1§", 1),
                                           ("§3§ ASC", 3)], art)
    put("group-scrambled", dims, "group", [("§3§", 3), ("§2§", 2), ("§1§", 1)], art)
    put("same-text", ["5 AS tint", "5 AS tint"], "order", [("§2§", 2), ("§1§", 1)])
    put("unnamed", ["3", "8 + 4", "9"], "order", [("§1§", 1), ("§2§ DESC", 2)])
    put("aggregate-count", ["p.ink AS tone", "COUNT(*) AS dots"], "group", [("§1§", 1)], art)
    put("order-after-group", dims, "order", [("§3§", 3), ("§1§ DESC", 1)],
        art + "\nGROUP BY 1, 2, 3")
    put("comments", ["1 AS red", "2 AS blue"], "order", [("/* key */ §2§ ASC", 2)],
        prefix="-- 色阶\n")
    put("group-constant", ["2 AS plate", "4 AS grid"], "group", [("§2§", 2), ("§1§", 1)])

    group = "alias"
    put("order-output", dims, "order", [("§NOTCH§ DESC", 3), ("§tone§", 1), ("§width§", 2)], art)
    put("group-output", dims, "group", [("§width§", 2), ("§notch§", 3), ("§Tone§", 1)], art)
    put("mixed-keys", ["4 AS LowBand", "9 AS HighBand"], "order",
        [("§highband§ NULLS FIRST", 2), ("§1§ DESC", 1)])
    put("order-label", ["9 AS centre", "3 AS width"], "order", [("§width§", 2)])
    put("group-label", ["8 AS h", "4 AS w"], "group", [("§w§", 2), ("§h§", 1)])
    put("quoted-case", ['6 AS "Band"', '3 AS "band"'], "order", [('§"Band"§', 1), ("§band§", 2)])
    put("quoted-utf8", ['2 AS "边框"', '9 AS "色调"'], "order",
        [('§"色调"§ ASC', 2), ('§"边框"§', 1)])
    put("escaped-quote", ['5 AS "row""name"', "2 AS shade"], "group", [('§"row""name"§', 1)])
    put("mixed-case", ["8 AS MiXeD", '2 AS "MIXED"'], "order", [("§mixed§", 1), ('§"MIXED"§', 2)])

    group = "precedence"
    put("order-input-homonym", ["4 AS ink", "p.pad AS width"], "order", [("§ink§", 1)], art)
    put("group-input-homonym", ["4 AS ink"], "group", [("§ink§", "input-priority")], art)
    put("known-input", ["p.gap AS border"], "order", [("§pad§", "input-only")], art)
    put("open-order", ["7 AS margin"], "order", [("§margin§", 1)], "\nFROM palette")
    put("open-group", ["7 AS margin"], "group", [("§margin§", "unknown-input")], "\nFROM palette")
    put("qualified", ["7 AS pad"], "order", [("p.§pad§", "qualified-input")], art)
    put("embedded-name", ["7 AS gap"], "order", [("§gap§ + 3", "input-expression")], art)
    put("embedded-integer", dims, "order", [("§1§ + p.pad", "arithmetic")], art)
    put("group-expression", ["9 AS gap"], "group", [("§gap§ + 4", "input-expression")], art)

    group = "scope"
    put("second-statement", ["3 AS paper", "4 AS pen"], "order", [("§pen§", 2), ("§1§", 1)],
        prefix="SELECT 1 AS pen, 2 AS paper¶ ORDER BY pen;\n")
    put("first-statement", ["9 AS pad", "4 AS tint"], "order", [("§pad§", 1)],
        suffix=";\nSELECT 2 AS tint, 1 AS pad¶ ORDER BY pad")
    put("group-in-second", ["2 AS width", "3 AS span"], "group", [("§span§", 2)],
        prefix="SELECT 4 AS span¶ GROUP BY 1;\n")
    put("inner-order", ["2 AS ink", "8 AS pad"], "order", [("§pad§", 2), ("§1§", 1)],
        prefix="SELECT s.ink AS pad, s.pad AS ink FROM (", suffix=") AS s ORDER BY pad")
    put("outer-order", ["s.ink AS pad", "s.pad AS ink"], "order", [("§pad§", 1), ("§ink§", 2)],
        "\nFROM (SELECT 2 AS ink, 8 AS pad¶ ORDER BY pad, 1) AS s")
    put("cte-inner", ["4 AS shade", "6 AS step"], "group", [("§shade§", 1), ("§2§", 2)],
        prefix="WITH pixels AS (", suffix=") SELECT step AS shade FROM pixels ORDER BY shade")
    put("cte-outer", ["shade AS brush", "step AS weight"], "order", [("§weight§", 2)],
        "\nFROM pixels", prefix="WITH pixels AS (SELECT 4 AS shade, 6 AS step)\n")
    put("absent-outer", ["s.pad AS band"], "order", [("§ink§", "inner-only")],
        "\nFROM (SELECT 1 AS pad FROM (SELECT 2 AS ink) AS t) AS s")

    group = "limits"
    put("zero", dims, "order", [("§0§", "nonpositive")], art)
    put("beyond-group", ["9 AS level"], "group", [("§2§", "out-of-bounds")])
    put("beyond-order", ["2 AS pen", "3 AS brush"], "order", [("§3§", "out-of-bounds")])
    put("unknown-star", ["*"], "order", [("§1§", "star-expansion")], "\nFROM sheets")
    put("qualified-star", ["s.*", "3 AS unit"], "order", [("§2§", "star-expansion")], "\nFROM sheets s")
    put("duplicate-order", ["1 AS tip", "3 AS TIP"], "order", [("§tip§", "ambiguous-alias")])
    put("duplicate-group", ["1 AS edge", "8 AS edge"], "group", [("§edge§", "ambiguous-alias")])
    put("implicit-conflict", ["p.ink", "3 AS ink"], "order", [("§ink§", "ambiguous-alias")], art)
    put("distinct-case", ['3 AS "TONE"'], "order", [("§tone§", "missing-alias")])
    put("unknown-output", ["2 AS hue"], "order", [("§stroke§", "missing-alias")])
    return examples


def prepare(*, explicit=False):
    rows, tasks = [], []
    sources = set()
    for case in examples(explicit=explicit):
        sql = case["sql"]
        sources.add(sql)
        for label in case["labels"]:
            span = label["span"]
            task = dict(file=FILE, span=span, sql=sql)
            key = _digest(task)
            tasks.append(dict(id=key, **task))
            rows.append(dict(id=key, example=case["key"], group=case["group"], clause=case["clause"],
                             selection=_position(sql.encode(), span), **label))
    _check(len(tasks) == len({task["id"] for task in tasks}), "duplicate position")
    tasks.sort(key=lambda x: x["id"])
    counts = dict(sources=len(sources), examples=len({s["example"] for s in rows}), sites=len(rows),
                  byGroup=Counter(s["group"] for s in rows), byClause=Counter(s["clause"] for s in rows),
                  targets=Counter(s["expected"]["via"] if s["expected"] else "protect" for s in rows))
    return dict(policy=POLICY, querySha256=_digest(tasks), counts=counts, rows=rows), tasks


def frozen(cohort):
    manifest, tasks = prepare(explicit=cohort == "explicit")
    _check(_digest(manifest) == FROZEN[cohort] and _digest(tasks) == BLIND[cohort], "changed examples")
    return manifest, tasks


def syntax_inventory(manifest, tasks):
    """Observe parser alignment independently. Never change reference labels."""
    import tree_sitter_sql
    from tree_sitter import Language, Parser

    parser = Parser(Language(tree_sitter_sql.language()))
    sources = {t["id"]: t["sql"].encode() for t in tasks}
    rows = []
    for item in manifest["rows"]:
        root = parser.parse(sources[item["id"]]).root_node
        selected = root.descendant_for_byte_range(*item["span"])
        entry = dict(id=item["id"], parseError=root.has_error, selected=selected.type,
                     exact=list(selected.byte_range) == item["span"])
        if item["expected"]:
            target = item["expected"]["projection"]["byteOffset"]
            region = target["start"], target["end"]
            term = root.descendant_for_byte_range(*region)
            while term.parent and term.type != "term" and term.parent.byte_range == region:
                term = term.parent
            entry["termExact"] = term.byte_range == region and term.type == "term"
        rows.append(entry)
    return rows


def predict(tasks, inspector, fact, *, reverse=False):
    rows = []
    elapsed = Counter()
    for task in reversed(tasks) if reverse else tasks:
        row = dict(id=task["id"])
        for name in ("first", "repeat"):
            start = perf_counter_ns()
            try:
                if name == "first":
                    view = inspector({FILE: task["sql"].encode()})
                answer = view.at(FILE, *task["span"], facts=fact)
            except Exception as exc:
                row["exception"] = type(exc).__name__
                break
            finally:
                elapsed[name] += perf_counter_ns() - start
            row[name] = deepcopy(answer)
        rows.append(row)
    rows.sort(key=lambda r: r["id"])
    return dict(policy=POLICY, querySha256=_digest(tasks), fact=fact, reverse=reverse,
                timesMs={k: round(v / 1e6, 3) for k, v in elapsed.items()},
                rowsSha256=_digest(rows), rows=rows)


def _run(tasks, args):
    _check(_digest(tasks) == BLIND[args.cohort], "changed anonymous queries")
    from .public_python_bindings import engine_digest
    import jstring

    root = Path(jstring.__file__).parent
    _check(engine_digest(root) == args.engine_sha256, "engine mismatch")
    report = predict(tasks, jstring.Inspector, args.fact, reverse=args.reverse)
    _check(engine_digest(root) == args.engine_sha256, "engine changed")
    return dict(report, engineSha256=args.engine_sha256)


def classify(item, record, key):
    if "exception" in record:
        return "error", record["exception"]
    if "first" not in record or "repeat" not in record:
        return "missing", "incomplete pair"
    result = record["first"]
    if _digest(result) != _digest(record["repeat"]):
        return "unstable", "repeat differs"
    selection = item["selection"]
    if not _at(result, selection) or result.get("language") != "sql":
        return "misaligned", "selection"
    facts = result.get("facts")
    if not isinstance(facts, dict) or not isinstance(facts.get(key), dict):
        return "missing", "absent fact"
    fact = facts[key]
    reasons = fact.get("reasons")
    complete = fact.get("complete")
    if key in OLD:
        if complete is not True or reasons:
            return "incomplete-baseline", str((reasons or ["incomplete"])[0])
        if not all(k in fact for k in ("projection", "clause", "via", "ordinal")):
            return "context-only", None
    if _encode(fact.get("byteOffset")) != _encode(selection["byteOffset"]):
        return "misaligned", "fact"
    if complete is False and isinstance(reasons, list) and reasons and fact.get("projection") is None:
        return ("protected" if item["guard"] else "missed"), str(reasons[0])
    target = fact.get("projection")
    if (complete is not True or reasons != [] or type(fact.get("ordinal")) is not int
            or fact["ordinal"] < 1 or fact.get("via") not in ("ordinal", "alias")
            or fact.get("clause") not in ("group", "order") or not isinstance(target, dict)):
        return "invalid", "incomplete or malformed link"
    expected = item["expected"]
    if not expected:
        return "overclaimed", item["guard"]
    if any(fact[k] != expected[k] for k in ("ordinal", "via", "clause")):
        return "wrong-link", "wrong ordinal, clause or resolution"
    if not _at(target, expected["projection"]):
        return "wrong-link", "target coordinates"
    return "matched", None


def score(manifest, answers):
    _check(answers["policy"] == POLICY and manifest["querySha256"] == answers["querySha256"],
           "wrong query set")
    _check(_digest(answers["rows"]) == answers["rowsSha256"], "answer digest mismatch")
    key = answers["fact"]
    _check(key in (*OLD, NEW), "unsupported fact")
    index = {}
    for row in answers["rows"]:
        index.setdefault(row["id"], []).append(row)
    rows, requested = [], set()
    for item in manifest["rows"]:
        id_ = item["id"]
        requested.add(id_)
        records = index.get(id_, [])
        if len(records) == 1:
            grade, reason = classify(item, records[0], key)
        elif not records:
            grade, reason = "missing", "absent prediction"
        else:
            grade, reason = "duplicate", "duplicate prediction"
        ref = item["expected"]["via"] if item["expected"] else "protect"
        rows.append(dict(id=id_, example=item["example"], group=item["group"], clause=item["clause"],
                         reference=ref, grade=grade, reason=reason))
    extra = [r["id"] for r in answers["rows"] if r["id"] not in requested]
    summary = {}
    for dimension in ("reference", "clause", "group"):
        groups = {}
        for row in rows:
            groups.setdefault(row[dimension], Counter())[row["grade"]] += 1
        summary[dimension] = groups
    return dict(policy=POLICY, fact=key, manifestSha256=_digest(manifest), extras=extra,
                engineSha256=answers.get("engineSha256"), answersSha256=answers["rowsSha256"],
                gradesSha256=_digest([rows, extra]), rows=rows, summary=summary,
                totals=Counter(r["grade"] for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "predict", "score"))
    parser.add_argument("--cohort", choices=tuple(FROZEN), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--queries", type=Path)
    parser.add_argument("--answers", type=Path)
    parser.add_argument("--fact", choices=(*OLD, NEW))
    parser.add_argument("--engine-sha256")
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.command == "predict":
        if not args.queries or not args.fact or not args.engine_sha256:
            parser.error("predict needs --queries, --fact and --engine-sha256")
        report = _run(json.loads(args.queries.read_bytes()), args)
        print(report["rowsSha256"], report["timesMs"])
    else:
        manifest, tasks = frozen(args.cohort)
        if args.command == "freeze":
            if not args.queries:
                parser.error("freeze needs --queries")
            report = dict(manifest=manifest, sha256=_digest(manifest),
                          alignment=syntax_inventory(manifest, tasks))
            _save(args.queries, tasks)
            print(report["sha256"], _digest(tasks))
        else:
            if not args.answers:
                parser.error("score needs --answers")
            report = score(manifest, json.loads(args.answers.read_bytes()))
            print(report["gradesSha256"])
    _save(args.out, report)


if __name__ == "__main__":
    main()
