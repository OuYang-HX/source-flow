"""Classify mandatory support calls, with the lexical site count retained as a proxy."""
from collections import Counter
from hashlib import sha256
import json

from jstring import Inspector
from jstring.architecture import Architecture
from . import chapter_probe as base, finite_positions
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json
from .scaling import HERE, digest

RULES, LANGUAGES = base.RULES, base.LANGUAGES
GENERATOR = "46f1a1d4a8eeeb386e7c3d0161980db446744216596947853771b5be7792bc14"
REGISTERED = "6a4d1b7cb636e095e3724087991779353388da7cb7fcd160477b324c84d4cb91"
CASES = "0a3ab4c92d37695e9a67e101704e87587b9e7a8fcab521f131f35003abade739"
ARMS = ("before", "after")


def boards():
    from . import ivory_cases
    record = HERE / "results" / "ivory_cases" / "registration.json"
    _check(digest(HERE / "ivory_cases.py") == GENERATOR and digest(record) == REGISTERED,
           "different support registration")
    cases = ivory_cases.cases()
    raw = json.dumps(cases, ensure_ascii=False, sort_keys=True, separators=(",", ":"))+"\n"
    _check(sha256(raw.encode()).hexdigest() == CASES, "changed support exercises")
    _check(len(cases) == len({c["id"] for c in cases}) == 60 and
           len({c["family"] for c in cases}) == len({(c["family"], c["split"]) for c in cases}) == 30 and
           len({(c["family"], c["language"]) for c in cases}) == 60, "changed family split")
    _check(Counter((c["language"], c["split"], c["group"], c["expected"]) for c in cases) ==
           {(lang, phase, group, tag): weight for lang in LANGUAGES
            for phase, n in (("calibration", 5), ("heldout", 3))
            for group, tags, weight in (("regular", ("all", "some", "none"), n),
                                        ("protection", ("unknown",), 3)) for tag in tags},
           "changed group counts")
    out = []
    for c in cases:
        file, n, rows = c["file"], c["inputs"], c["rows"]
        _check(type(n) is int and 1 <= n <= 4, "invalid formals")
        if c["group"] == "regular":
            _check(type(rows) is list and rows == sorted(set(rows)) and
                   all(type(i) is int and 0 <= i < 1 << n for i in rows), "invalid terminal rows")
            result = "none" if not rows else "all" if len(rows) == 1 << n else "some"
            _check(result == c["expected"], "different dependence")
        else:
            _check(rows is None, "unexpected guard answer")
        out.append(dict(c, sources={file: c["source"]}, caller=[file, *c["entry"]],
                        target=[file, *c["component"]]))
    return out


def _capture(cases, points, baseline=False):
    answers = {}
    for c in cases:
        if c["caller"] not in points[c["id"]] or c["target"] not in points[c["id"]]:
            continue
        old = dict(version=1, kind="resource-sites", caller=c["caller"], resource=c["target"][0],
                   operations=[c["target"]], maximum=0)
        new = dict(version=1, kind="required-calls", caller=c["caller"], component=c["target"])
        queries = [old] if baseline else [old, new]
        view = Architecture(Inspector(c["sources"]))
        values = [base._ask(view, q) for q in queries]
        repeat = [base._ask(view, q) for q in reversed(queries)]
        single = [base._ask(Architecture(Inspector(c["sources"])), q) for q in queries]
        _check(_json(values) == _json(single) == _json(repeat[::-1]), "order-dependent call report")
        answers[c["id"]] = values
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, base._points(cases, binary), baseline)


legacy = base.legacy


def _observe(c, item, anchors, arm):
    if item is None:
        return dict(outcome="missed", sent=False)
    status = item["status"]
    _check(status in {"deviation", "conforms", "unknown"}, "unexpected status")
    sent = status != "conforms"
    if c["group"] == "protection":
        return dict(outcome="refused" if status == "unknown" and not item["complete"] else "failed", sent=sent)
    if not item["complete"]:
        return dict(outcome="unknown", sent=sent)
    matches = (c["expected"] == "all") == sent
    if arm == "after":
        def ref(value):
            cell = value["byteOffset"]
            return [value["file"], cell["start"], cell["end"]]

        union = set()
        size = 1 << c["inputs"]
        for site in item["sites"]:
            caller, callee = ref(site["caller"]), ref(site["target"])
            span = ref(site)
            _check(caller in anchors and callee in anchors and span[0] == caller[0]
                   and caller[1] <= span[1] < span[2] <= caller[2], "bad invocation position")
            _check(site["rows"] and sorted(set(site["rows"])) == site["rows"] and
                   all(type(i) is int and 0 <= i < size for i in site["rows"]), "bad invocation rows")
            if callee == c["target"]:
                union.update(site["rows"])
        matches = (matches and item["check"] == "required-calls" and item["inputs"] == size
                   and item["comparison"] == c["expected"] and item["observed"] == len(c["rows"])
                   and _json(item["requiredRows"]) == _json(c["rows"]) == _json(sorted(union)))
    return dict(outcome="exact" if matches else "wrong", sent=sent)


def _summary(rows):
    ordinary = [r for r in rows if r["group"] == "regular"]
    guards = [r for r in rows if r["group"] == "protection"]
    result = dict(regular=len(ordinary), protection=len(guards))
    for arm in ARMS:
        counts = Counter(r[arm]["outcome"] for r in ordinary)
        for r in ordinary:
            label = r["expected"] == "all"
            sent = r[arm]["sent"]
            counts[("T" if sent == label else "F") + ("P" if sent else "N")] += 1
        counts["refused"] = sum(r[arm]["outcome"] == "refused" for r in guards)
        counts["guardFailures"] = len(guards) - counts["refused"]
        result[arm] = {k: counts[k] for k in ("exact", "unknown", "wrong", "missed", "refused", "guardFailures",
                                             "TP", "FP", "TN", "FN")}
    result["regressions"] = sum(r["before"]["outcome"] in {"exact", "refused"} and
                                r["after"]["outcome"] != r["before"]["outcome"] for r in rows)
    return result


def _score(cases, packet):
    points, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(base._points(cases)),
           "changed declaration positions")
    _check(set(answers) == {c["id"] for c in cases if c["caller"] in points[c["id"]]
                            and c["target"] in points[c["id"]]}, "changed target set")
    rows = []
    for c in cases:
        record = {k: c[k] for k in ("id", "family", "language", "split", "group", "expected")}
        for arm, item in zip(ARMS, answers.get(c["id"], (None, None)), strict=True):
            record[arm] = _observe(c, item, points[c["id"]], arm)
        rows.append(record)
    return dict(positions=sum(map(len, points.values())), targets=len(answers), records=rows, total=_summary(rows),
                splits={k: _summary([r for r in rows if r["split"] == k]) for k in ("calibration", "heldout")},
                languages={k: _summary([r for r in rows if r["language"] == k]) for k in sorted(LANGUAGES)})


def score(packet):
    return _score(boards(), packet)


def project(report):
    out = []
    for lang, tally in sorted(report["languages"].items()):
        current = tally["after"]
        if current["exact"] != 24 or current["refused"] != 6 or tally["regressions"]:
            continue
        held = _summary([r for r in report["records"] if r["language"] == lang and r["split"] == "heldout"])
        if held["after"]["TP"] == 3 and held["after"]["TN"] == 6:
            out.append(dict(cwe=1101, language=lang, contract="generated-required-support-call",
                            positive=3, negative=6, positiveMissed=0, negativeRetained=0, unknown=0))
    return out
