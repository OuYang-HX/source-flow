"""Compare existing text bounds with exact input partitions over the same data."""
from collections import Counter
from hashlib import sha256
import json

from jstring import Request
from . import axis_probe as selector, fact_cost as cost, finite_positions, palette_probe as previous
from .replay import _check, _json
from .scaling import HERE, digest

FACT = "argument_sources"
OPTIONS = {"boundary": "function", "choices": "boolean-text"}
ROOT = HERE / "results" / "tempera"
RULES = selector.RULES
GENERATOR = "8fc7977993e9f352049f67b867b41ebaf8623e2d2bcbf99df9f0d13a8297eccd"
REGISTERED = "9f3e81390fd9af162052bfa8b019820b91582f7a4b3f5aec77ecad657602ff99"
CASES = "a3918815ea90da46747ddafefc3a62d198f9103918a3a6158798e94cd146887f"
LANGUAGES = frozenset({"java", "javascript", "typescript", "tsx", "arkts", "python"})
_ARMS = ("before", "after")
_REFUSED = {"unsupported", "exhausted", "indeterminate"}


class _Choices(cost.Comparison):
    def header(self, jobs, engine):
        return dict(super().header(jobs, engine), protocol="text-choices-v1", beforeFact="value")

    def trial(self, jobs, arm, engine):
        if arm == "before":
            return cost.Comparison("value", None, None).trial(jobs, arm, engine)
        return super().trial(jobs, arm, engine)


TIMER = _Choices(FACT, None, OPTIONS)


def boards():
    from . import tempera_cases
    _check(digest(HERE / "tempera_cases.py") == GENERATOR and
           digest(HERE / "results" / "tempera_cases" / "registration.json") == REGISTERED,
           "different registration")
    cases = tempera_cases.cases()
    payload = json.dumps(cases, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
    _check(sha256(payload.encode()).hexdigest() == CASES, "different cases")
    _check(len(cases) == len({c["id"] for c in cases}) == 144, "different exercises")
    _check(Counter((c["language"], c["split"], c["group"], c["expected"]) for c in cases) ==
           {(lang, split, group, label): count for lang in LANGUAGES
            for split, size in (("calibration", 6), ("heldout", 4))
            for group, labels, count in (("regular", ("fixed", "varies"), size),
                                         ("protection", ("unknown",), 2)) for label in labels},
           "different partitions")
    _check(len({c["family"] for c in cases}) == 24 and
           all(len({(c["language"], c["family"]) for c in cases if c["language"] == lang}) == 24
               for lang in LANGUAGES), "different family count")
    _check(len({(c["family"], c["split"]) for c in cases}) == 24, "family crosses partition")
    for c in cases:
        _check(type(c["inputs"]) is int and 1 <= c["inputs"] <= 4, "invalid domain")
        values = c["outputs"]
        if c["group"] == "regular":
            _check(type(values) is list and len(values) == 1 << c["inputs"] and
                   all(v is None or type(v) is str for v in values), "invalid output vector")
            shape = set(values) - {None}
            _check(shape and ("fixed" if len(shape) == 1 else "varies") == c["expected"], "incorrect class")
        else:
            _check(values is None, "unexpected guard oracle")
    return cases


def _capture(cases, points, *, baseline=False):
    answers = {}
    for c in cases:
        if previous._hit(c, points):
            span = c["file"], c["start"], c["end"]
            jobs = [Request(*span, "value"), Request(*span, FACT, {"boundary": "function"})]
            if not baseline:
                jobs.append(Request(*span, FACT, OPTIONS))
            answers[c["id"]] = previous._execute(c, jobs)
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, selector._points(cases, binary), baseline=baseline)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:2] for k, v in packet["answers"].items()})


def _groups(values):
    groups = {}
    for i, v in enumerate(values):
        groups.setdefault(v, []).append(i)
    return sorted(rows for value, rows in groups.items() if value is not None), groups.get(None, [])


def _axes(values, dimensions):
    # Group by all other input bits. Each bucket must contain exactly two rows.
    out = []
    for j in range(dimensions):
        pairs = {}
        for i, value in enumerate(values):
            pairs.setdefault(i & ~(1 << j), []).append(value)
        out.append([any(a is not None and b is not None and a != b for a, b in pairs.values()),
                    any((a is None) != (b is None) for a, b in pairs.values())])
    return out


def _decision(c, raw, fact):
    part = previous._fact(c, raw, fact)
    if raw["reason"] != "solved":
        _check(raw["reason"] in _REFUSED and (part is None or not part["complete"] and part["reasons"]),
               "unexplained refusal")
        return None
    _check(part is not None and part["complete"] and not part["reasons"] and not raw["diagnostics"],
           "unexpected partial answer")
    return part


def _answers(c, raw):
    if raw is None:
        return dict(outcome="missed", sent=False), dict(outcome="missed", sent=False), {}
    old, structure, new = raw
    value = _decision(c, old, "value")
    graph = _decision(c, structure, FACT)
    choice = _decision(c, new, FACT)
    literal = graph is not None and graph["comparison"] == "literal-only"
    fixed = value is not None and value["kind"] == "string" and type(value["value"]) is str
    finite = value is not None and value["kind"] == "finite"
    details = dict(literalOnly=literal, candidateSet=finite)
    if c["group"] == "protection":
        return (dict(outcome="failed" if fixed else "refused", sent=not fixed),
                dict(outcome="failed" if choice is not None else "refused", sent=choice is None), details)
    values = c["outputs"]
    truth = set(values) - {None}
    details.update(exactCandidates=bool(finite and set(value["value"]) == truth),
                   missedCandidate=bool(finite and not truth <= set(value["value"])))
    before = "unknown"
    if fixed:
        before = "exact" if {value["value"]} == truth else "wrong"
    elif details["missedCandidate"]:
        before = "wrong"
    after, sent = "unknown", True
    if choice is not None:
        _check(choice["scope"] == "boolean-text" and not choice["indexUsed"] and choice["assumptions"]
               and choice["evidence"] and choice["status"] == "solved", "missing partition assumptions")
        for point in choice["evidence"]:
            selector._site(c, point)
        for slot in choice["parameters"]:
            previous._span(c, slot)
        axes = [[v["changesValue"], v["changesReach"]] for v in choice["parameters"]]
        expected = [c["expected"], len(values), *_groups(values), _axes(values, c["inputs"])]
        actual = [choice["comparison"], choice["inputs"], choice["groups"], choice["excluded"], axes]
        after = "exact" if _json(expected) == _json(actual) else "wrong"
        sent = choice["comparison"] != "fixed"
    return dict(outcome=before, sent=not fixed), dict(outcome=after, sent=sent), details


def _summary(rows):
    ordinary = [r for r in rows if r["group"] == "regular"]
    guards = [r for r in rows if r["group"] == "protection"]
    result = dict(regular=len(ordinary), protection=len(guards))
    for arm in _ARMS:
        counts = Counter(r[arm]["outcome"] for r in ordinary)
        for r in ordinary:
            wanted = r["expected"] == "varies"
            counts[("T" if wanted == r[arm]["sent"] else "F") + ("P" if r[arm]["sent"] else "N")] += 1
        counts["refused"] = sum(r[arm]["outcome"] == "refused" for r in guards)
        counts["guardFailures"] = len(guards) - counts["refused"]
        result[arm] = {k: counts[k] for k in ("exact", "unknown", "missed", "wrong", "TP", "FP", "TN", "FN",
                                            "refused", "guardFailures")}
    result["regressions"] = sum(r["before"]["outcome"] in {"exact", "refused"}
                                and r["after"]["outcome"] != r["before"]["outcome"] for r in rows)
    result["evidence"] = {k: sum(bool(r["detail"].get(k)) for r in ordinary)
                          for k in ("literalOnly", "candidateSet", "exactCandidates", "missedCandidate")}
    result["evidence"]["variesWithLiteralLeaves"] = sum(
        r["expected"] == "varies" and r["detail"].get("literalOnly", False) for r in ordinary)
    return result


def _score(cases, packet):
    points, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(selector._points(cases)),
           "different identifier positions")
    _check(set(answers) == {c["id"] for c in cases if previous._hit(c, points)}, "incomplete queries")
    records = []
    for c in cases:
        r = {k: c[k] for k in ("id", "family", "language", "group", "split", "expected")}
        r["before"], r["after"], r["detail"] = _answers(c, answers.get(c["id"]))
        records.append(r)
    return dict(positions=sum(map(len, points.values())), targets=len(answers), total=_summary(records),
                splits={k: _summary([r for r in records if r["split"] == k]) for k in ("calibration", "heldout")},
                languages={k: _summary([r for r in records if r["language"] == k]) for k in sorted(LANGUAGES)},
                records=records)


def score(packet):
    return _score(boards(), packet)


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key not in packet["answers"]:
            continue
        jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end")})
        original, _, choices = packet["answers"][key]
        expected["before"][key], expected["after"][key] = original, choices
        for group in (c["group"], c["split"], "label-" + c["expected"], "lang-" + c["language"]):
            groups.setdefault(group, []).append(key)
    return jobs, expected, groups
