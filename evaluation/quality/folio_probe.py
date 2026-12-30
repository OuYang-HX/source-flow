"""Compare local partitions and partitions across records and direct text helpers."""
from collections import Counter

from jstring import Request
from . import axis_probe as selector, fact_cost, paired_questions as paired
from . import palette_probe as check, tempera_probe as text
from .replay import _check, _json

HASHES = {
    "generator": "b910ffc53133c80a246d44580e53bf9e522b9487dd4543854a849727cf9fa91e",
    "registration": "502a633d34bb4dc889746f49877cf9bf331d4888c974df4c2370dca6df98fad3",
    "cases": "97c0b32b6f1f2329c04bf6a2ade69844ac9e0896ea0634c50a8c5c655188e01f",
    "size": 165
}
FACT = "argument_sources"
OLD = {"boundary": "function", "choices": "boolean-text"}
NEW = {"boundary": "function", "choices": "composed-text"}
TIMER = fact_cost.Comparison(FACT, OLD, NEW)
LANGUAGES = {"record-text": text.LANGUAGES - {"java"}, "return-text": text.LANGUAGES}


def boards():
    rows = paired.registered("folio", HASHES)
    _check(Counter((r["model"], r["language"], r["group"]) for r in rows) ==
           {(model, lang, group): n for model, langs in LANGUAGES.items() for lang in langs
            for group, n in (("regular", 12), ("protection", 3))}, "different text population")
    _check(Counter(c["split"] for c in rows) == dict(calibration=77, heldout=88), "different split")
    return _validate(rows)


def _validate(rows):
    for c in rows:
        vals = c["outputs"]
        if c["group"] == "protection":
            _check(c["expected"] == "unknown" and vals is None, "unexpected protection label")
        else:
            _check(type(vals) is list and len(vals) == 1 << c["inputs"] and
                   all(v is None or type(v) is str for v in vals), "invalid output vector")
            groups = set(vals) - {None}
            _check(groups and c["expected"] == ("fixed" if len(groups) == 1 else "varies"),
                   "inconsistent answer partition")
    return rows


def capture(binary, *, baseline=False):
    return _capture(boards(), binary, baseline)


def _capture(cases, binary, baseline):
    points = paired.identifiers(cases, binary)
    answers = {}
    for c in cases:
        if check._hit(c, points):
            questions = [Request(c["file"], c["start"], c["end"], FACT, option)
                         for option in ((OLD,) if baseline else (OLD, NEW))]
            answers[c["id"]] = check._execute(c, questions)
    return dict(anchors=points, answers=answers)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def _observe(c, response, arm, anchors):
    value = text._decision(c, response, FACT)
    if c["group"] == "protection":
        return dict(outcome="refused" if value is None else "failed", sent=value is None)
    if value is None:
        return dict(outcome="unknown", sent=True)
    scope = (OLD if arm == "before" else NEW)["choices"]
    _check(value["scope"] == scope and value["assumptions"] and value["evidence"] and not value["indexUsed"],
           "unexpected text scope")
    for item in value["evidence"]:
        selector._site(c, item)
    for item in value["parameters"]:
        check._span(c, item)
    vals = c["outputs"]
    expected = [c["expected"], len(vals), *text._groups(vals), text._axes(vals, c["inputs"])]
    axes = [[p["changesValue"], p["changesReach"]] for p in value["parameters"]]
    result = [value["comparison"], value["inputs"], value["groups"], value["excluded"], axes]
    return dict(outcome="exact" if _json(result) == _json(expected) else "wrong",
                sent=value["comparison"] != "fixed")


def score(packet):
    return _score(boards(), packet)


def _score(cases, packet):
    points, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(selector._points(cases)),
           "different text anchors")
    _check(set(answers) == {c["id"] for c in cases if check._hit(c, points)}, "missing text questions")
    return paired.report(cases, points, answers, _observe, lambda c: c["expected"] == "varies")


def workload(packet):
    return _workload(boards(), packet)


def _workload(cases, packet):
    def job(c):
        return {k: c[k] for k in ("id", "file", "source", "start", "end")}
    return paired.workload(cases, packet["answers"], job)
