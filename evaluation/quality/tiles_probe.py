"""Fresh and offline observation of fixed-width rows in neutral drawing examples."""
from __future__ import annotations

from collections import Counter

from jstring import Request
from . import palette_probe as previous, tiles_cost as cost, tiles_grading
from .palette_probe import FACT, LANGUAGES, locator
from .replay import _check, _json
from .scaling import HERE, digest, read

REGISTERED = "04a1a867a44adf1fc0cef9add3c44d150e1a425a3732c847db7c812abc6b5717"
GENERATOR = "ce65bd0bada08f194c796cc06d42f328658778dc3893ef086f63dce970a3ff70"
ROOT = HERE / "results" / "tiles"
METRICS = {
    231: ("surplus", "excess-values-above-declared-capacity"),
    238: ("trailing", "incomplete-last-record"),
    240: ("misses", "equal-columns-in-complete-records"),
}


def boards():
    from . import tiles_cases
    registration = HERE / "results" / "tiles_cases" / "registration.json"
    _check(digest(registration) == REGISTERED and read(registration) == tiles_cases.registration()
           and digest(HERE / "tiles_cases.py") == GENERATOR, "changed exercise registration")
    rows = tiles_cases.frozen()
    _check(len(rows) == len({c["id"] for c in rows}) == 324 and
           Counter((c["language"], c["group"]) for c in rows) ==
           {(lang, group): n * (2 if lang == "go" else 1)
            for lang in LANGUAGES for group, n in (("regular", 24), ("protection", 3))},
           "different language or example count")
    return rows


def _contract(c):
    return dict(require="row-layout", **c["layout"])


def _queries(c, baseline=False):
    where = c["file"], c["start"], c["end"], FACT
    requests = [Request(*where)]
    if not baseline:
        requests.append(Request(*where, _contract(c)))
    return requests


def capture(binary, grammars, *, baseline=False):
    cases = boards()
    points = locator.anchors(previous._selections(cases), binary, grammars)
    return dict(anchors=points, answers={
        c["id"]: previous._execute(c, _queries(c, baseline)) for c in cases if previous._hit(c, points)
    })


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def _observe(c, replies):
    _check(type(replies) is list and len(replies) == 2, "incomplete pair")
    before, after = replies
    _check(before["reason"] == after["reason"], "contract changed status")
    old, fact = (previous._fact(c, row, FACT) for row in replies)
    if before["reason"] != "solved":
        _check(_json(before) == _json(after) and after["diagnostics"] and
               (fact is None or (fact["comparison"] == "unknown" and fact["complete"] is False and
                                 not {"layout", "initial", "final", "value"}.intersection(fact))),
               "incomplete answer leaked values")
        return None
    _check(old["complete"] is True and old["comparison"] == "unrequested" and
           old["kind"] == "sequence-state" and old["status"] == "solved" and
           before["diagnostics"] == after["diagnostics"] == [] and
           type(old["length"]) is int and old["length"] == len(old["final"]),
           "unexpected baseline")
    _check(fact["metric"] == "row-layout" and fact["comparison"] in ("matches", "differs")
           and _json(fact) == _json(dict(old, layout=fact["layout"], comparison=fact["comparison"],
                                       metric="row-layout")), "changed underlying observations")
    details = dict(fact["layout"])
    spec = {k: details.pop(k) for k in ("width", "rows", "equal")}
    _check(_json(spec) == _json(c["layout"]), "contract echo changed")
    ok = not any(details[k] for k in ("shortfall", "surplus", "trailing", "misses"))
    _check(ok == (fact["comparison"] == "matches"), "inconsistent decision")
    return dict(values=fact["final"], **details)


def _score(cases, packet):
    _check(set(packet) == {"anchors", "answers"}, "invalid envelope")
    anchors, replies = packet["anchors"], packet["answers"]
    expected = locator.positions(previous._selections(cases))
    _check(_json(expected) == _json(anchors), "different offline sites")
    selected = {c["id"]: c for c in cases if previous._hit(c, anchors)}
    _check(replies.keys() == selected.keys(), "changed requests")
    responses = {i: _observe(c, replies[i]) for i, c in selected.items()}
    report = tiles_grading.grade(cases, anchors, responses)
    report.update(positions=sum(map(len, anchors.values())), targets=len(selected))
    return report


def score(packet):
    return _score(boards(), packet)


def project(report):
    """Only register supported, two-sided conditions. Never infer a parent entry."""
    eligible = []
    groups = report["byLanguage"]
    _check(groups.keys() == LANGUAGES, "changed language inventory")
    for number, (metric, contract) in METRICS.items():
        for lang, summary in sorted(groups.items()):
            values = summary["metrics"][metric]
            queue = values["refined"]
            pos, neg = values["positives"], values["negatives"]
            if not (pos and neg and summary["passed"] == summary["guards"] > 0 and
                    not summary["wrong"] and not values["wrong"] and
                    values["exact"] > 0 and queue["TN"] > 0 and queue["TP"] > 0):
                continue
            answered = {entry["expected"][metric] for entry in report["details"]
                        if entry["language"] == lang and entry["status"] == "exact"}
            if answered == {True, False}:
                eligible.append(dict(cwe=number, language=lang, contract=contract, positive=pos,
                                     negative=neg, positiveMissed=queue["FN"], negativeRetained=queue["FP"],
                                     unknown=values["unknown"]))
    return eligible


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        name = c["id"]
        if name not in packet["answers"]:
            continue
        job = {k: c[k] for k in ("id", "file", "source", "start", "end")}
        jobs.append(dict(job, contract=_contract(c)))
        expected["before"][name], expected["after"][name] = packet["answers"][name]
        for key in ("lang-" + c["language"], c["group"]):
            groups.setdefault(key, []).append(name)
    return jobs, expected, groups
