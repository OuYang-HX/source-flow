"""Predeclared loop board scoring. Only the selected span reaches the query API."""
from __future__ import annotations

from collections import Counter
from math import comb
from pathlib import Path

from jstring import Inspector, Request
from . import nest_anchors as locator, nest_cost as cost, nest_grading as grading
from .replay import _check, _json
from .scaling import HERE, digest, read

ENGINE = "8cebeaa0e1fed12667b37687f487f758ccd96621cb38285aa4a1a24a7afadd40"
COUNT = "d39284b285d66b7ef3593554d319bdf1c67b06d43feb66422a569da1604ad77c"
GROWTH = "95ffde82e6a83e135bb04993a1a615cd93d6fa1c0946fae19fbb6d71bef0eeac"
LANGUAGES = frozenset({"java", "javascript", "typescript", "tsx", "arkts",
                       "python", "go", "c", "cpp", "rust"})
FACT = "loop_work"
ROOT = HERE / "results" / "nest"


def boards():
    from . import nest_cases, drawing_degree
    student = HERE / "results"
    for module, name, sha, source in (
        (nest_cases, "nest_cases", COUNT, "a5bf28f3ce85e5a05aa8b062be8a833ba391c1d9b0a3eab93dd8dd87922fd0c2"),
        (drawing_degree, "drawing_degree", GROWTH, "ab37986437cb7045d5acf07e363b6bc98550b57a2d8f9a364f2faefd9448015f"),
    ):
        entry = student / name / "registration.json"
        _check(digest(entry) == sha and digest(HERE / f"{name}.py") == source
               and _json(read(entry)) == _json(module.registration()), "changed registration")
    counts, growth = nest_cases.frozen(), drawing_degree.frozen()
    _check(Counter(c["language"] for c in counts if c["group"] == "regular") ==
           dict.fromkeys(LANGUAGES, 24) and len(counts) == 290, "count denominator")
    _check(Counter(c["language"] for c in counts if c["group"] == "protection") ==
           dict.fromkeys(LANGUAGES, 5), "protection denominator")
    _check(Counter(c["language"] for c in growth) == dict.fromkeys(LANGUAGES, 24) and
           sum(c["degree"] > c["maxDegree"] for c in growth) == 120, "growth denominator")
    return dict(entries=counts, growth=growth)


def _selections(cases):
    return [{k: c[k] for k in ("id", "language", "source")} for c in cases]


def _queries(key, case):
    where = case["file"], case["start"], case["end"], FACT
    if key == "entries":
        return [Request(*where, dict(size=n, maximum=case["maximum"]))
                for n in range(case["nMax"] + 1)]
    return [Request(*where, dict(maxDegree=case["maxDegree"]))] + [
        Request(*where, dict(size=n, maximum=0)) for n in range(8)]


def _execute(case, requests):
    view = Inspector({case["file"]: case["source"]})
    answers = [d.to_dict() for d in view.decide_many(requests)]
    others = [d.to_dict() for d in view.decide_many(reversed(requests))]
    _check(_json(answers) == _json(others[::-1]), "different batch order")
    independent = [Inspector({case["file"]: case["source"]}).decide(r).to_dict() for r in requests]
    _check(_json(answers) == _json(independent), "different individual request")
    return answers


def _hit(c, points):
    return [c["start"], c["end"]] in points[c["id"]]


def capture(binary, grammars):
    """No interpreter evaluates any lesson. Persist every complete decision."""
    packet = {}
    for key, cases in boards().items():
        locations = locator.anchors(_selections(cases), binary, grammars)
        answers = {case["id"]: _execute(case, _queries(key, case))
                   for case in cases if _hit(case, locations)}
        packet[key] = dict(anchors=locations, answers=answers)
    return packet


def _decimal(value):
    return (type(value) is str and value.isascii() and value.isdigit() and
            0 < len(value) <= 78 and (value == "0" or value[0] != "0"))


def _check_poly(fact, field, degree, size=None, count=None):
    values = fact[field]
    _check(fact["basis"] == "binomial" and type(degree) is int and 0 <= degree <= 6
           and type(values) is list and len(values) == degree + 1
           and all(map(_decimal, values)) and (degree == 0 or values[-1] != "0"), "bad polynomial")
    if size is not None:
        calculated = sum(int(a) * comb(size, i) for i, a in enumerate(values))
        _check(_decimal(count) and count == str(calculated), "inconsistent answer")


def _answer(case, request, row):
    reason = row["reason"]
    _check(set(row) == {"reason", "answer", "diagnostics"} and type(row["diagnostics"]) is list,
           "wrong decision schema")
    if reason in grading.UNKNOWN and row["answer"] is None:
        _check(row["diagnostics"], "missing diagnostics")
        return dict(reason=reason)
    answer = row["answer"]
    _check(answer["file"] == case["file"] and answer["language"] == case["language"]
           and _json(answer["byteOffset"]) == _json(dict(start=case["start"], end=case["end"]))
           and set(answer["facts"]) == {FACT}, "wrong selection")
    fact = answer["facts"][FACT]
    _check(fact["kind"] == "loop-work" and fact["status"] == reason
           and fact["complete"] is (reason == "solved") and fact["reasons"] == row["diagnostics"],
           "wrong fact status")
    if reason in grading.UNKNOWN:
        _check(fact["reasons"] and fact["comparison"] == "unknown" and
               not {"count", "coefficients", "totalCount", "totalCoefficients"}.intersection(fact),
               "incomplete answer must not have counts")
        return dict(reason=reason)
    _check(reason == "solved" and not row["diagnostics"] and fact["assumptions"]
           and type(fact["depth"]) is int and 1 <= fact["depth"] <= 6
           and len(fact["evidence"]) == fact["depth"], "inconsistent evidence")
    size = request.contract.get("size")
    _check_poly(fact, "coefficients", fact["degree"], size, fact.get("count"))
    _check_poly(fact, "totalCoefficients", fact["totalDegree"], size, fact.get("totalCount"))
    _check(fact["degree"] <= fact["totalDegree"] <= fact["depth"], "wrong degrees")
    if size is None:
        _check(fact["metric"] == "total-degree", "wrong growth metric")
        value, maximum = str(fact["totalDegree"]), request.contract["maxDegree"]
    else:
        _check(fact["metric"] == "innermost-entries", "wrong count metric")
        value, maximum = fact["count"], request.contract["maximum"]
    _check(fact["comparison"] == ("exceeded" if int(value) > maximum else "within"),
           "inconsistent contract")
    return dict(reason=reason, count=value, comparison=fact["comparison"])


def _degree_case(case):
    # Reuse the same binary queue accounting for one growth budget per case.
    return dict(case, group="regular", nMax=0, counts=[case["degree"]], maximum=case["maxDegree"])


def score(packet):
    data = boards()
    _check(packet.keys() == data.keys(), "missing board")
    summaries = {}
    for key, cases in data.items():
        part = packet[key]
        points, raw = part["anchors"], part["answers"]
        _check(set(part) == {"anchors", "answers"} and
               _json(points) == _json(locator.positions(_selections(cases))), "different loop inventory")
        _check(raw.keys() == {c["id"] for c in cases if _hit(c, points)}, "different hit set")
        grades, extra = {}, []
        for case in cases:
            name = case["id"]
            if name not in raw:
                continue
            records = raw[name]
            answers = [_answer(case, req, row) for req, row in
                       zip(_queries(key, case), records, strict=True)]
            grades[name] = answers if key == "entries" else answers[:1]
            if key == "growth":
                for n, (truth, pred, row) in enumerate(zip(case["totals"], answers[1:],
                                                          records[1:], strict=True)):
                    value = row["answer"]["facts"][FACT]["totalCount"] if pred["reason"] == "solved" else None
                    if value != str(truth):
                        extra.append(dict(id=name, n=n, expected=str(truth), obtained=value))
        labels = cases if key == "entries" else list(map(_degree_case, cases))
        result = grading.grade(labels, points, grades)
        result["sites"] = sum(map(len, points.values()))
        result["targets"] = len(grades)
        if key == "growth":
            total = len(cases) * 8
            result["totalEntries"] = dict(expected=total, located=len(raw) * 8,
                correct=len(raw) * 8 - len(extra), unlocated=total-len(raw)*8, differences=extra)
        summaries[key] = result
    return summaries


def workload(packet):
    """Isolate source construction and all decision checking from the timed calls."""
    cases = boards()["entries"]
    jobs, expected, changed, languages = [], {}, {}, {}
    answers = packet["entries"]["answers"]
    for c in cases:
        name = c["id"]
        if name not in answers:
            continue
        job = {k: c[k] for k in ("id", "file", "source", "start", "end", "maximum")}
        jobs.append(dict(job, size=c["nMax"]))
        expected[name] = answers[name][-1]
        if c["nMax"]:
            changed[name] = answers[name][0]
        else:
            changed[name] = _execute(c, [Request(c["file"], c["start"], c["end"], FACT,
                                     dict(size=1, maximum=c["maximum"]))])[0]
        languages.setdefault(c["language"], []).append(name)
    return jobs, expected, changed, languages
