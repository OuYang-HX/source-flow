"""Match identifier anchors and score structural routes in inert drawing exercises."""
from collections import Counter
from unittest.mock import patch
import os

from tree_sitter import Parser

from jstring import Request
from jstring.languages import grammar
from . import axis_grading, fact_cost as cost, finite_positions, palette_probe as previous
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json
from .scaling import HERE, digest, read

FACT = "argument_sources"
OPTIONS = {"returns": "parameters"}
TIMER = cost.Comparison(FACT, None, OPTIONS)
ROOT = HERE / "results" / "axis"
REGISTERED = "077538aed6ba49599c5b3523d0ec9d662bb91f7e76e3ba8aa7fa859533338709"
GENERATOR = "5f8efa3365f6de23cfc52b2cdebc96f5ae9a4be6f3f3ead80996166ca2dc5f73"
LANGUAGES = frozenset(EXTENSIONS.values())
KINDS = {lang: "identifier" for lang in LANGUAGES}
RULES = {"read-" + ext: KINDS[lang] for ext, lang in EXTENSIONS.items()}


def boards():
    from . import axis_cases
    path = HERE / "results" / "axis_cases" / "registration.json"
    _check(digest(HERE / "axis_cases.py") == GENERATOR and digest(path) == REGISTERED
           and _json(axis_cases.registration()) == _json(read(path)), "different registration")
    cases = axis_cases.frozen()
    _check(len(cases) == len({r["id"] for r in cases}) == 280 and
           Counter((c["language"], c["group"]) for c in cases) ==
           {(lang, group): n for lang in LANGUAGES for group, n in (("regular", 24), ("protection", 4))},
           "different exercises")
    return cases


def _points(cases, binary=None):
    if binary is not None:
        ext = {v: k for k, v in EXTENSIONS.items()}
        names = {c["id"]: f"Drawing{n}.{ext[c['language']]}" for n, c in enumerate(cases)}
        files = {names[c["id"]]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            hits = finite_positions.collect(files, RULES)
        return {key: [[a, b] for _, a, b in hits[file]] for key, file in names.items()}

    parsers, result = {}, {}
    for c in cases:
        lang = c["language"]
        if lang not in parsers:
            parsers[lang] = Parser(grammar(lang))
        root = parsers[lang].parse(c["source"].encode()).root_node
        positions = []
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type == KINDS[lang]:
                positions.append(list(node.byte_range))
            stack.extend(node.named_children)
        result[c["id"]] = sorted(positions)
    return result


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


def _site(c, node):
    _check(node["file"] == c["file"], "foreign position")
    previous._span(c, node)
    offset = node["byteOffset"]
    return [offset["start"], offset["end"]]


def _routes(c, row, enabled):
    f = previous._fact(c, row, FACT)
    if row["reason"] != "solved":
        _check(f is None or (f["complete"] is False and f["reasons"]), "unexplained refusal")
        return None
    _check(f["complete"] is True and not f["reasons"] and f["paths"] and
           not f["truncated"] and not row["diagnostics"], "partial result")
    routes = []
    for path in f["paths"]:
        end = path["terminal"]
        _check(path["complete"] and not path["reasons"] and end["kind"] == "literal",
               "unexpected terminal")
        links = []
        for step in path["steps"]:
            kind = step["kind"]
            if kind == "return-argument":
                _check(enabled and type(step["index"]) is int and 0 <= step["index"] < 8, "unexpected link")
                link = {k: _site(c, step[k]) for k in ("call", "argument", "formal", "returned")}
                target = _site(c, step["target"])
                _check(all(target[0] <= a < b <= target[1] for a, b in (link["formal"], link["returned"]))
                       and link["call"][0] < link["argument"][0] < link["argument"][1] < link["call"][1],
                       "misplaced return evidence")
                links.append(dict(link, index=step["index"]))
            else:
                for location in step.values():
                    if type(location) is dict and "byteOffset" in location:
                        _site(c, location)
        routes.append(dict(terminal=_site(c, end["site"]), links=links))
    return routes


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
                results[arm][key] = _routes(c, row, arm == "after")
    return dict(axis_grading.grade(cases, points, results), positions=sum(map(len, points.values())),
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
