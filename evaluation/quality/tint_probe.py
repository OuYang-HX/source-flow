"""Frozen, non-executing SQL term selections from separate classroom and public controls."""
from collections import Counter
from hashlib import sha256
import json
import os
from unittest.mock import patch

from tree_sitter import Parser

from jstring import Request
from jstring.languages import grammar
from . import fact_cost as cost, finite_positions, palette_probe, tint_grading
from .replay import _check, _json
from .scaling import HERE, digest

ROOT = HERE / "results" / "tint"
FACT = "sql_logic"
OPTIONS = {"dialect": "sqlite", "builtins": "standard"}
RULES = {"expression-sql": "term"}
TIMER = cost.Comparison(FACT, None, OPTIONS)
REGISTERED = {
    "tint_cases.py": "89064084d3b61c854dda5ef6f767b91b8c9d582e940e2b32467c744b007944da",
    "results/tint_cases/registration.json": "2902c96bebb1b7a432a52b7b35e4e68a866cb7cb4c681974c7b173afae3ec8fd",
    "sqlite_lessons.py": "9509c7608d0eb372fa74f58dda23717a865e0b995d768af13b7fbdfc14970eae",
    "results/sqlite_lessons/registration.json": "6f01a6b02408db8e64f2359c1c4fd449d09dd0a3209caf1e166f73070a1d9ddf",
    "results/sqlite_lessons/sources.json": "19c9ac1a345525f958cf11bca43877104229fdea52c190eca975fb9d256f4d89",
    "results/sqlite_lessons/inputs.jsonl": "4bf2d52e648d092b097500e77e102e55f5863ea28ee33b2f3796ad091afd0dd8",
    "results/sqlite_lessons/labels.jsonl": "d94edad9f80cc931a3622f6f5cef5c6778fe4ce451a271879bcb0b440c050238",
}


def _rows(name):
    path = HERE / "results" / "sqlite_lessons" / (name + ".jsonl")
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def boards():
    from . import tint_cases

    for name, expected in REGISTERED.items():
        _check(digest(HERE / name) == expected, "changed public or classroom registration")
    cases = [dict(row, group="protection" if row["guard"] else "regular")
             for row in tint_cases.cases()]
    public, labels = _rows("inputs"), _rows("labels")
    labelled = {r["id"]: r["value"] for r in labels}
    _check(len(labelled) == len(labels) == len(public) and
           set(labelled) == {r["id"] for r in public}, "different label inventory")
    for row in public:
        data = row["sql"].encode()
        split = "holdout" if int(sha256(data).hexdigest(), 16) % 5 == 0 else "train"
        _check(row["split"] == split, "changed assignment")
        cases.append(dict(id="official-" + str(row["id"]), family="sqlite", start=row["start"],
                          end=row["end"], source=row["sql"], guard=False,
                          expected=labelled[row["id"]], group=split))
    _check(Counter(r["group"] for r in cases) == dict(regular=182, protection=16, train=12, holdout=4),
           "changed groups")
    _check(len(cases) == len({r["id"] for r in cases}), "duplicate selection")
    for c in cases:
        _check(0 <= c["start"] < c["end"] <= len(c["source"].encode()), "bad span")
    return [dict(c, language="sql", file="drawing.sql") for c in cases]


def _points(cases, binary=None):
    if binary is not None:
        names = {c["id"]: f"Drawing{i}.sql" for i, c in enumerate(cases)}
        files = {names[c["id"]]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            hits = finite_positions.collect(files, RULES)
        return {k: [[a, b] for _, a, b in hits[file]] for k, file in names.items()}
    parser, points = Parser(grammar("sql")), {}
    for c in cases:
        stack, locations = [parser.parse(c["source"].encode()).root_node], []
        while stack:
            node = stack.pop()
            if node.type == "term":
                locations.append(list(node.byte_range))
            stack.extend(node.named_children)
        points[c["id"]] = sorted(locations)
    return points


def _capture(cases, points, baseline=False):
    arms = (None,) if baseline else (None, OPTIONS)
    answers = {}
    for c in cases:
        if palette_probe._hit(c, points):
            questions = [Request(c["file"], c["start"], c["end"], FACT, opt) for opt in arms]
            answers[c["id"]] = palette_probe._execute(c, questions)
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, _points(cases, binary), baseline)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def _observe(c, row, arm):
    part = palette_probe._fact(c, row, FACT)
    reason = row["reason"]
    if reason != "solved":
        _check(part is None or part["complete"] is False, "non-answer marked complete")
        return dict(reason=reason)
    _check(part["complete"] is True and not row["diagnostics"] and not part["reasons"]
           and part["rowCount"] == 1 and part["filterTruth"] == "absent", "expected one row")
    value = part["value"]
    _check((type(value) is int and part["kind"] == "integer") or
           (value is None and part["kind"] == "null"), "wrong scalar kind")
    if arm == "after":
        _check(part.get("assumptions"), "missing SQLite assumptions")
    selection = dict(start=c["start"], end=c["end"])
    terms = [p for p in part["evidence"] if p["role"] == "projection"]
    _check(len(terms) == 1 and terms[0]["file"] == c["file"]
           and _json(terms[0]["byteOffset"]) == _json(selection), "missing SQL evidence")
    return dict(reason=reason, value=value)


def _score(cases, packet):
    points = packet["anchors"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(_points(cases)),
           "different term locations")
    selected = {c["id"] for c in cases if palette_probe._hit(c, points)}
    replies = packet["answers"]
    _check(set(replies) == selected, "different selections")
    observed = {arm: {} for arm in tint_grading.ARMS}
    for c in cases:
        key = c["id"]
        if key in replies:
            for arm, row in zip(tint_grading.ARMS, replies[key], strict=True):
                observed[arm][key] = _observe(c, row, arm)
    return dict(tint_grading.grade(cases, selected, observed),
                positions=sum(map(len, points.values())), targets=len(selected))


def score(packet):
    return _score(boards(), packet)


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key in packet["answers"]:
            jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end")})
            expected["before"][key], expected["after"][key] = packet["answers"][key]
            groups.setdefault(c["group"], []).append(key)
    return jobs, expected, groups
