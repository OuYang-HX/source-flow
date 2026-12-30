"""Compare a declared ordered-prefix question with the legacy DDL inventory."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from unittest.mock import patch

from tree_sitter import Parser

from jstring import Request
from jstring.languages import grammar
from . import fact_cost as cost, finite_positions, palette_probe as previous
from .replay import _check, _json
from .scaling import HERE, digest

FACT = "sql_indexes"
OPTIONS = {"access": "ordered-prefix"}
ROOT = HERE / "results" / "mosaic"
GENERATOR = "534c2151284dd2bacfca13d7cc46d9d4e6372b7ffef5cfb5efe5512173fff610"
REGISTERED = "cef63c6511e95f07e2ed6bc838a4a99f8b90dd1ae4ad2164c7e684ea31f4dc46"
CASES = "2adb1df34955dc68cc73e5ffc3362ca68178e5fe5bff23f54ba8764ee202c951"
LANGUAGES = frozenset({"sql"})
EXTENSIONS = {"sql": "sql"}
RULES = {"index-read-sql": "identifier"}
TIMER = cost.Comparison(FACT, None, OPTIONS)
_ARMS = ("before", "after")


def boards():
    from . import mosaic_cases
    path = HERE / "results" / "mosaic_cases" / "registration.json"
    _check(digest(HERE / "mosaic_cases.py") == GENERATOR and digest(path) == REGISTERED,
           "changed registration")
    rows = mosaic_cases.cases()
    raw = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    _check(sha256(raw).hexdigest() == CASES, "changed cases")
    _check(len(rows) == len({c["id"] for c in rows}) == len({c["file"] for c in rows}) == 112,
           "wrong size")
    _check(Counter((r["group"], r["split"]) for r in rows) ==
           {("regular", "calibration"): 72, ("regular", "heldout"): 24,
            ("protection", "calibration"): 8, ("protection", "heldout"): 8}, "changed partitions")
    families = defaultdict(set)
    for r in rows:
        families[r["family"]].add(r["split"])
    _check(len(families) == 20 and all(len(v) == 1 for v in families.values()), "family leakage")
    return [dict(r, language="sql") for r in rows]


def _locations(cases, binary=None):
    names = {c["id"]: f"Q{i}.sql" for i, c in enumerate(cases)}
    if binary is not None:
        files = {names[c["id"]]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            hits = finite_positions.collect(files, RULES)
        return {key: [[a, b] for _, a, b in hits[file]] for key, file in names.items()}
    parser, points = Parser(grammar("sql")), {}
    for c in cases:
        stack = [parser.parse(c["source"].encode()).root_node]
        spans = []
        while stack:
            node = stack.pop()
            if node.type == "identifier":
                spans.append(list(node.byte_range))
            stack.extend(node.named_children)
        points[c["id"]] = sorted(spans)
    return points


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
    return _capture(cases, _locations(cases, binary), baseline=baseline)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def _grade(c, row):
    guard = c["group"] == "protection"
    if row is None:
        return ("guardFailures" if guard else "missed"), False
    fact = previous._fact(c, row, FACT)
    if row["reason"] != "solved":
        if guard:
            refused = row["reason"] in {"unsupported", "exhausted", "indeterminate"}
            return ("refused" if refused else "guardFailures"), False
        return "unknown", True
    if guard:
        return "guardFailures", False
    _check(fact["kind"] == "ordered-index-prefix" and fact["status"] == "solved" and
           fact["complete"] and fact["assumptions"] and not fact["reasons"] and not row["diagnostics"],
           "unexplained decision")
    check = fact["evidence"]
    _check([x["role"] for x in check[:2]] == ["table", "reference"] and
           check[1]["byteOffset"] == dict(start=c["start"], end=c["end"]), "wrong table evidence")
    for item in check:
        _check(item["file"] == c["file"], "foreign evidence")
        previous._span(c, item)
    width = sum(v["role"] == "index" for v in check)
    candidates = fact["candidates"]
    _check(all(len(line) == width and all(type(n) is int and 0 <= n <= 16 for n in line)
               for line in candidates), "invalid candidate shape")
    _check(fact["prefixes"] == [max(line, default=0) for line in candidates], "inconsistent prefix")
    exact = fact["comparison"] == c["expected"] and _json(c["prefixes"]) == _json(fact["prefixes"])
    return ("exact" if exact else "wrong"), fact["comparison"] == "uncovered"


def _score(cases, packet):
    points, answers = packet["anchors"], packet["answers"]
    _check(_json(_locations(cases)) == _json(points), "different SQL identifier positions")
    _check(set(answers) == {c["id"] for c in cases if previous._hit(c, points)}, "wrong target set")
    keys = "exact wrong unknown missed refused guardFailures TP TN FP FN".split()
    groups, regressions = {}, []
    reasons = {arm: Counter() for arm in _ARMS}
    for c in cases:
        states = []
        for arm, row in zip(_ARMS, answers.get(c["id"], [None, None]), strict=True):
            state, sent = _grade(c, row)
            states.append(state)
            reasons[arm][row["reason"] if row else "missed"] += 1
            for tag in ("total", c["group"], c["split"], "label-"+c["expected"]):
                counts = groups.setdefault(tag, {a: Counter(dict.fromkeys(keys, 0)) for a in _ARMS})[arm]
                counts[state] += 1
                if c["group"] == "regular":
                    positive = c["expected"] == "uncovered"
                    counts[("T" if sent == positive else "F") + ("P" if sent else "N")] += 1
        if states[0] in ("exact", "refused") and states[0] != states[1]:
            regressions.append(c["id"])
    return dict(positions=sum(map(len, points.values())), targets=len(answers), reasons=reasons,
                regressions=regressions, **groups)


def score(packet):
    return _score(boards(), packet)


def project(scores):
    """A declared search strategy only. No claims about a database plan."""
    row = scores["total"]["after"]
    if (row["exact"] != 96 or row["refused"] != 16 or scores["regressions"] or row["FP"] or row["FN"]
            or min(row["TP"], row["TN"]) <= 0 or not scores["heldout"]["after"]["TP"]
            or not scores["heldout"]["after"]["TN"]):
        return []
    held = scores["heldout"]["after"]
    _check(held["TP"] + held["TN"] == 24, "changed held distribution")
    return [dict(cwe=1067, language="sql", contract="assumed-leading-key-search",
                 positive=held["TP"], negative=held["TN"], positiveMissed=0, negativeRetained=0, unknown=0)]


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key not in packet["answers"]:
            continue
        jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end")})
        expected["before"][key], expected["after"][key] = packet["answers"][key]
        for group in (c["group"], c["split"], "label-" + c["expected"]):
            groups.setdefault(group, []).append(key)
    return jobs, expected, groups
