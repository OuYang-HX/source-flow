"""Compare shared-input piecewise shifts without changing the earlier numeric oracle."""
from collections import Counter

from jstring import Request
from . import fact_cost as cost, finite_positions, palette_probe, ruler_probe as base, ruler_study
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "papyrus"
FACT = base.FACT
OPTIONS = {"copies": "piecewise"}
RULES = base.RULES
TIMER = cost.Comparison(FACT, base.OPTIONS, OPTIONS)
REGISTRATION = "d710d2fa62fdfaffa02ffa560d96d2afac011b56fb408a82f6ab9b23f72b4f6b"
GENERATOR = "e1a19b52a928938c84820b7b522ee81e8852ad66f12ac69e851e4d88555f306b"


def _select(c):
    start, end = c["target"]
    _check(c["storage"] in ("long", "int") and c["inputs"] in (256, 65536)
           and type(start) is type(end) is int and 0 <= start < end <= len(c["source"].encode()),
           "invalid arithmetic exercise")
    return dict(c, file="Paper.java", language="java", guard=c["group"] == "protection",
                start=start, end=end, reached=c["inputs"])


def boards():
    from . import papyrus_cases
    reg = HERE / "results" / "papyrus_cases" / "registration.json"
    _check(digest(HERE / "papyrus_cases.py") == GENERATOR and digest(reg) == REGISTRATION
           and _json(read(reg)) == _json(papyrus_cases.registration()), "different exercises")
    cases = [_select(c) for c in papyrus_cases.frozen()]
    _check(len(cases) == len({c["id"] for c in cases}) == len({c["source"] for c in cases}) == 96
           and Counter((c["split"], c["group"]) for c in cases) ==
           {("calibration", "regular"): 48, ("holdout", "regular"): 24,
            ("calibration", "protection"): 12, ("holdout", "protection"): 12}, "changed split")
    return cases


def _capture(cases, binary, baseline=False):
    points = base._points(cases, binary)
    options = (base.OPTIONS,) if baseline else (base.OPTIONS, OPTIONS)
    replies = {}
    for case in cases:
        if palette_probe._hit(case, points):
            requests = [Request(case["file"], case["start"], case["end"], FACT, opt) for opt in options]
            replies[case["id"]] = palette_probe._execute(case, requests)
    return dict(anchors=points, answers=replies)


def capture(binary, *, baseline=False):
    return dict(_capture(boards(), binary, baseline), history=_capture(base.boards(), binary, baseline))


def _first(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def legacy(packet):
    return dict(_first(packet), history=_first(packet["history"]))


def _score(cases, packet):
    result = base._current(cases, packet)
    result["splits"] = {}
    for split in ("calibration", "holdout"):
        subset = [c for c in cases if c["split"] == split]
        keys = {c["id"] for c in subset}
        sample = {k: {i: v for i, v in packet[k].items() if i in keys} for k in ("anchors", "answers")}
        result["splits"][split] = base._current(subset, sample)["total"]
    categories = {c["id"]: c["split"] for c in cases}
    for item in result["cases"]:
        item["split"] = categories[item["id"]]
    return result


def score(packet):
    _check(set(packet) == {"anchors", "answers", "history"}, "different evidence")
    previous = ruler_study.raw()
    replay = packet["history"]
    _check(set(replay) == {"anchors", "answers"} and _json(_first(replay)) ==
           _json(dict(anchors=previous["anchors"], answers={k: v[1:] for k, v in previous["answers"].items()})),
           "earlier composed answers changed")
    return dict(_score(boards(), packet), history=base._current(base.boards(), replay))


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for case in boards():
        key = case["id"]
        if key not in packet["answers"]:
            continue
        jobs.append({k: case[k] for k in ("id", "file", "source", "start", "end")})
        expected["before"][key], expected["after"][key] = packet["answers"][key]
        for name in (case["group"], "split-" + case["split"]):
            groups.setdefault(name, []).append(key)
    return jobs, expected, groups
