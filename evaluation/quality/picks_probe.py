"""Measure identity correlations at registered returns. No example is run."""
from collections import Counter
from itertools import combinations

from tree_sitter import Parser

from jstring import Request
from jstring.languages import grammar
from . import boolean_locator as locator, fact_cost as cost, palette_probe as previous, picks_grading
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "picks"
LANGUAGES = frozenset({"python", "java", "javascript", "typescript", "tsx", "arkts"})
FACT = "identities"
OPTIONS = {"returns": "parameters"}
TIMER = cost.Comparison(FACT, None, OPTIONS)
REGISTERED = "d6c426776036de4d05c4b6db7cbac5efa6eb975f1eb9a1bc651cda184e2e9959"
GENERATOR = "a5931e0a42a6b89a1fb1cb62d5958e2357ffd767b9c311fa0fc504ecba26c480"


def boards():
    from . import picks_cases
    path = HERE / "results" / "picks_cases" / "registration.json"
    _check(digest(path) == REGISTERED and digest(HERE / "picks_cases.py") == GENERATOR
           and read(path) == picks_cases.registration(), "changed exercise registration")
    cases = picks_cases.frozen()
    _check(len(cases) == len({r["id"] for r in cases}) == 240 and
           Counter((case["language"], case["group"]) for case in cases) ==
           {(lang, group): size for lang in LANGUAGES for group, size in (("regular", 36), ("protection", 4))},
           "different cohort")
    return cases


def _points(cases, binary=None):
    if binary is not None:
        ext = {lang: k for k, lang in locator.LANG.items()}
        names = {r["id"]: str(i) + "." + ext[r["language"]] for i, r in enumerate(cases)}
        located = locator.scan({names[r["id"]]: r["source"] for r in cases}, binary)
        return {k: [[h["start"], h["end"]] for h in located[name] if h["role"] == "return"]
                for k, name in names.items()}
    parsers, found = {}, {}
    for r in cases:
        lang = r["language"]
        if lang not in parsers:
            parsers[lang] = Parser(grammar(lang))
        root = parsers[lang].parse(r["source"].encode()).root_node
        result = found[r["id"]] = []
        stack = [root] if not root.has_error else []
        while stack:
            node = stack.pop()
            children = [c for c in node.named_children if not c.is_extra]
            if node.type == "return_statement" and len(children) == 1:
                value = children[0]
                if value.type == "expression_list":
                    parts = [c for c in value.named_children if not c.is_extra]
                    value = parts[0] if len(parts) == 1 else None
                if value is not None:
                    result.append(list(value.byte_range))
            stack.extend(reversed(children))
        result.sort()
    return found


def _capture(cases, points, *, baseline=False):
    answers = {}
    for case in cases:
        if not previous._hit(case, points):
            continue
        args = case["file"], case["start"], case["end"], FACT
        queries = [Request(*args)]
        if not baseline:
            queries.append(Request(*args, OPTIONS))
        answers[case["id"]] = previous._execute(case, queries)
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, _points(cases, binary), baseline=baseline)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def _pair(c, row, linked):
    f = previous._fact(c, row, FACT)
    if row["reason"] != "solved":
        _check(f is None or (f["complete"] is False and not f.get("pairs") and not f.get("returnLinks")),
               "partial identity result")
        return "unknown"
    _check(f["complete"] is True and not row["diagnostics"] and not f["reasons"] and
           f["kind"] == "local-identities" and f["point"] == "after-statement"
           and type(f["frames"]) is int and 1 <= f["frames"] <= 32, "wrong identity scope")
    slots = {v["id"]: v for v in f["variables"]}
    _check(len(slots) == len(f["variables"]) and all(type(k) is int for k in slots), "duplicate slots")
    values = {r["id"] for r in f["allocations"]}
    _check(len(values) == len(f["allocations"]) and all(type(i) is int for i in values), "bad allocation ids")
    for v in slots.values():
        _check(v["visible"] is True and type(v["unknown"]) is bool and
               all(type(i) is int and i in values for i in v["objects"]) and
               (v["objects"] or v["unknown"]), "invalid identity source")
    pairs = {(p["left"], p["right"]): p["relation"] for p in f["pairs"]}
    _check(len(pairs) == len(f["pairs"]) and set(pairs) == set(combinations(slots, 2)), "incomplete pairs")
    for (i, j), value in pairs.items():
        unknown = slots[i]["unknown"] or slots[j]["unknown"]
        _check(value == "unknown" if unknown else value in {"may", "must", "distinct"}, "inconsistent pair")
    if linked:
        _check(type(f["returnLinks"]) is type(f["boundaries"]) is list, "missing return evidence")
        for link in f["returnLinks"]:
            _check(link["kind"] == "parameter-argument" and link["callerFile"] == link["calleeFile"]
                   == c["file"] and type(link["parameterIndex"]) is int and
                   0 <= link["parameterIndex"] < 64, "different return scope")
            for parent, child in (("callee", "parameter"), ("call", "argument")):
                a, b = link[parent + "ByteOffset"], link[child + "ByteOffset"]
                _check(0 <= a["start"] < b["start"] < b["end"] <= a["end"] <= len(c["source"].encode()),
                       "invalid return edge")
    else:
        _check("returnLinks" not in f, "changed baseline")
    target = [k for k, v in slots.items() if v["name"] in (c["left"], c["right"])]
    if len(target) != 2 or {slots[k]["name"] for k in target} != {c["left"], c["right"]}:
        return "unknown"
    return pairs[tuple(target)]


def _score(cases, packet):
    points, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(_points(cases)),
           "different positions")
    _check(set(answers) == {c["id"] for c in cases if previous._hit(c, points)}, "incomplete requests")
    results = dict(before={}, after={})
    for c in cases:
        key = c["id"]
        if key in answers:
            for arm, row in zip(results, answers[key], strict=True):
                results[arm][key] = _pair(c, row, arm == "after")
    return dict(picks_grading.grade(cases, points, results), positions=sum(map(len, points.values())),
                targets=len(answers))


def score(packet):
    return _score(boards(), packet)


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key not in packet["answers"]:
            continue
        jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end")})
        expected["before"][key], expected["after"][key] = packet["answers"][key]
        for group in (c["group"], "lang-" + c["language"]):
            groups.setdefault(group, []).append(key)
    return jobs, expected, groups
