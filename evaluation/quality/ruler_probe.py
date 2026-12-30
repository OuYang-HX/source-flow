"""A frozen comparison of stable integer facts with and without stepwise copies."""
from collections import Counter
import os
from unittest.mock import patch

from tree_sitter import Parser

from jstring import Request
from jstring.languages import grammar
from . import fact_cost as cost, finite_positions, local_predicates as grades, palette_probe, stable_study
from .replay import _check, _json
from .scaling import HERE, digest

ROOT = HERE / "results" / "ruler"
FACT = "stable_constraints"
OPTIONS = {"copies": "composed"}
RULES = {"operation-java": "binary_expression"}
TIMER = cost.Comparison(FACT, None, OPTIONS)
REGISTRATION = "40d69c82985a9c027002e6d872cef4f56146b83d5bcee932142af829860d0718"
GENERATOR = "6433a6ac5140a4aab99189ede4b25fcb762d20f47de445185bae7d0d9f3cba6d"
ARMS = ("before", "after")


def boards():
    from . import ruler_cases
    _check(digest(HERE / "ruler_cases.py") == GENERATOR and
           digest(HERE / "results" / "ruler_cases" / "registration.json") == REGISTRATION,
           "different arithmetic exercises")
    cases = ruler_cases.cases()
    _check(len(cases) == len({c["id"] for c in cases}) == 116 and
           Counter(c["guard"] for c in cases) == {False: 96, True: 20}, "changed inventory")
    return [dict(c, file="Paint.java", language="java",
                 group="protection" if c["guard"] else "regular") for c in cases]


def _points(cases, binary=None):
    if binary is not None:
        names = {c["id"]: f"Paint{i}.java" for i, c in enumerate(cases)}
        files = {names[c["id"]]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            hits = finite_positions.collect(files, RULES)
        return {k: [[a, b] for _, a, b in hits[file]] for k, file in names.items()}

    parser, result = Parser(grammar("java")), {}
    for c in cases:
        sites = []
        stack = [parser.parse(c["source"].encode()).root_node]
        while stack:
            node = stack.pop()
            if node.type == "binary_expression":
                sites.append(list(node.byte_range))
            stack.extend(node.named_children)
        result[c["id"]] = sorted(sites)
    return result


def _ask(c, baseline):
    options = (None,) if baseline else (None, OPTIONS)
    requests = [Request(c["file"], c["start"], c["end"], FACT, opt) for opt in options]
    return palette_probe._execute(c, requests)


def capture(binary, *, baseline=False):
    cases = boards()
    points = _points(cases, binary)
    selected = {c["id"]: _ask(c, baseline) for c in cases if palette_probe._hit(c, points)}
    previous = {c["id"]: _ask(c, baseline) for c in stable_study.inputs()}
    return dict(anchors=points, answers=selected, history=previous)


def legacy(packet):
    return dict(anchors=packet["anchors"], **{
        name: {k: v[:1] for k, v in packet[name].items()} for name in ("answers", "history")
    })


def _truth(c):
    values = c["values"]
    _check(type(values) is list and values and all(type(v) is int for v in values)
           and values == sorted(set(values)) and 0 < c["reached"] <= c["inputs"]
           and c["storage"] in ("int", "long") and type(c["guard"]) is bool, "invalid truth")
    line = c["source"].encode()[:c["start"]].count(b"\n") + 1
    item = dict(id=c["id"], source=c["source"], file=c["file"],
                site=dict(line=line, byteOffset=dict(start=c["start"], end=c["end"])))
    label = dict(id=c["id"], family=c["family"], storage=c["storage"], inputType="byte-inputs",
                 mode="narrow", transport=False, track=c["group"], runs=grades.points(*values))
    return item, label


def _pair(q, label, replies):
    _check(len(replies) == 2, "one answer per option required")
    records = []
    for decision in replies:
        reply = stable_study._adapt(decision, FACT)
        row = grades.judge(q, label, reply)
        if decision.get("answer") is None:
            _check(decision["reason"] != "solved" and decision.get("diagnostics"), "empty answer")
            row["metric"] = "no-answer"
        records.append(row)
    return records


def _statistics(pairs, missed=0):
    counts = {}
    for index, name in enumerate(ARMS):
        rows = [pair[index] for pair in pairs]
        counts[name] = grades.tally(rows)
        counts[name]["missed"] = missed
    for field in ("strictSuccess", "extremaTight", "soundSupport"):
        counts[field + "Lost"] = sum(bool(a[field] and not b[field]) for a, b in pairs)
        counts[field + "Gained"] = sum(bool(b[field] and not a[field]) for a, b in pairs)
    counts["transitions"] = dict(Counter(a["metric"] + "/" + b["metric"] for a, b in pairs))
    counts["size"] = len(pairs) + missed
    return counts


def _current(cases, packet):
    points, answers = packet["anchors"], packet["answers"]
    _check(_json(points) == _json(_points(cases)), "different selections")
    _check(set(answers) == {c["id"] for c in cases if palette_probe._hit(c, points)}, "missing answer")
    details, groups, skipped = [], {}, Counter()
    for c in cases:
        key = c["id"]
        item, label = _truth(c)
        record = dict(id=key, group=c["group"], family=c["family"])
        pair = _pair(item, label, answers[key]) if key in answers else None
        for group in (c["group"], "family/" + c["family"]):
            groups.setdefault(group, [])
            if pair is None:
                skipped[group] += 1
            else:
                groups[group].append(pair)
        record["outcome"] = [r["metric"] for r in pair] if pair else ["missed"] * 2
        details.append(record)
    totals = {k: _statistics(pairs, skipped[k]) for k, pairs in groups.items()}
    return dict(total={g: totals.pop(g) for g in ("regular", "protection")}, families=totals, cases=details,
                targets=len(answers), positions=sum(map(len, points.values())),
                inputs=sum(c["inputs"] for c in cases), reached=sum(c["reached"] for c in cases))


def score(packet):
    _check(set(packet) == {"anchors", "answers", "history"}, "unexpected evidence")
    previous = packet["history"]
    original = stable_study._load(stable_study.ROOT, "first", stable_study.FIRST)
    _check(_json({k: v[0] for k, v in previous.items()}) ==
           _json({k: v[FACT] for k, v in original.items()}), "legacy stable answers changed")
    results = _current(boards(), packet)
    old = {}
    for name, (queries, labels) in (("stable", stable_study._primary()), ("transfer", grades.freeze())):
        pairs = [_pair(q, y, previous[q["id"]]) for q, y in zip(queries, labels, strict=True)]
        old[name] = _statistics(pairs)
    _check(old["stable"]["size"] == 88 and old["transfer"]["size"] == 342, "changed prior groups")
    return dict(results, history=old)


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key in packet["answers"]:
            jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end")})
            expected["before"][key], expected["after"][key] = packet["answers"][key]
            groups.setdefault(c["group"], []).append(key)
    return jobs, expected, groups
