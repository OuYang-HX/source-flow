"""Do three Go declaration spellings preserve the same correlated ticket histories?"""
from collections import Counter, defaultdict
from time import perf_counter_ns
from unittest.mock import patch
import os

from jstring import Inspector, Request
from . import badge_grading, fact_cost as cost, finite_positions, pastel_probe as base
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json
from .scaling import HERE, digest, read

FACT = base.FACT
ROOT = HERE / "results" / "vellum"
REGISTERED = "12c4e48ced9a920af736d6f285a2e8acb1e8dd8045d4d030a6a713bafc90e93c"
GENERATOR = "11b5de85f6ccd8a3d8509c160aba3dcacb19b2c3bd0226bc0e6a4018a532d7d5"
LANGUAGES = frozenset({"go"})
RULES = {key: kind for key, kind in base.RULES.items() if EXTENSIONS[key.split("-")[-1]] == "go"}
VARIANTS = {"short", "typed", "inferred"}
SPLITS = ("calibration", "holdout", "replay")


def _adapt(row):
    data = row["source"].encode()

    def position(pair):
        a, b = pair
        _check(type(a) is type(b) is int and 0 <= a < b <= len(data), "invalid span")
        return dict(start=a, end=b)

    events = []
    for pair in row["events"]:
        loc = position(pair)
        spelling = data[slice(*pair)].split(b"(", 1)[0].strip()
        _check(spelling in {b"use", b"finish"}, "unknown marker")
        events.append(dict(loc, next=[2 if spelling == b"use" else 1] * 3))
    spec = dict(initial=0, phase="exit", allowed=[0, 1], events=events,
                tickets=[position(p) for p in row["tickets"]])
    return dict(row, **position(row["target"]), contract=spec, file=row["id"] + ".go")


def _families(rows):
    groups = defaultdict(list)
    for item in rows:
        if item["group"] == "regular":
            groups[item["family"]].append(item)
        else:
            _check(item["group"] == "protection" and item["variant"] == "guard" and item["rows"] is None,
                   "invalid guard")
    _check(len(groups) == 24, "expected 24 families")
    for items in groups.values():
        _check(len(items) == 3 and {item["variant"] for item in items} == VARIANTS and
               len({item["split"] for item in items}) == len({_json(item["rows"]) for item in items}) == 1,
               "different family labels, split or spellings")
    return groups


def boards():
    from . import vellum_cases
    path = HERE / "results" / "vellum_cases" / "registration.json"
    _check(digest(HERE / "vellum_cases.py") == GENERATOR and digest(path) == REGISTERED
           and _json(vellum_cases.registration()) == _json(read(path)), "different registration")
    rows = [_adapt(r) for r in vellum_cases.frozen()]
    _check(Counter((row["split"], row["group"]) for row in rows) ==
           {("calibration", "regular"): 48, ("holdout", "regular"): 24,
            ("calibration", "protection"): 4, ("holdout", "protection"): 4},
           "different group sizes")
    _families(rows)
    rows.extend(dict(c, split="replay", variant="replay") for c in base.boards() if c["language"] == "go")
    _check(len(rows) == len({r["id"] for r in rows}) == 108 and all(r["language"] == "go" for r in rows),
           "different exercise IDs")
    return rows


def _request(c, arm):
    spec = dict(c["contract"], returns="forwarded")
    if arm == "after":
        spec["declarations"] = "go-int"
    return Request(c["file"], c["start"], c["end"], FACT, spec)


def _capture(cases, points, baseline=False):
    arms = badge_grading.ARMS[:1] if baseline else badge_grading.ARMS
    answers = {c["id"]: base.previous._execute(c, [_request(c, arm) for arm in arms])
               for c in cases if base.previous._hit(c, points)}
    return dict(anchors=points, answers=answers)


def _points(cases, binary):
    # Reuse the existing Go selector without loading unrelated language plugins.
    names = {c["id"]: f"Drawing{n}.go" for n, c in enumerate(cases)}
    files = {names[c["id"]]: (None, c["source"], []) for c in cases}
    with patch.dict(os.environ, AST_GREP=str(binary)):
        hits = finite_positions.collect(files, RULES)
    return {key: [[a, b] for _, a, b in hits[file]] for key, file in names.items()}


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, _points(cases, binary), baseline)


legacy = base.legacy


def _score(cases, packet):
    # Both arms use nested forwarding. Check inner links in the baseline as well.
    report = base._score(cases, packet)
    points, answers = packet["anchors"], packet["answers"]
    for case in cases:
        key = case["id"]
        if key in answers:
            old = answers[key][0]
            _, edges = base._observe(case, old, "after", points[key])
            _, outer = base._observe(case, old, "before", points[key])
            report["edges"]["before"] += edges - outer
    records = {row["id"]: row for row in report["records"]}
    splits = {}
    for split in SPLITS:
        cohort = [r for r in cases if r["split"] == split]
        ids = {r["id"] for r in cohort}
        sample = {k: {i: v for i, v in packet[k].items() if i in ids} for k in ("anchors", "answers")}
        splits[split] = base._score(cohort, sample)["total"]
    registered = [r for r in cases if r["split"] != "replay"]
    parity = {}
    for family, group in sorted(_families(registered).items()):
        arms = {}
        for arm in badge_grading.ARMS:
            values = [records[r["id"]][arm] for r in group]
            arms[arm] = dict(same=len({_json(v["answer"]) for v in values}) == 1,
                             exact=all(v["outcome"] == "exact" for v in values))
        parity[str(family)] = dict(arms, split=group[0]["split"])
    for row in cases:
        key = row["id"]
        records[key].update(variant=row["variant"], split=row["split"], family=row.get("family"))
    return dict(report, splits=splits, parity=parity)


def score(packet):
    return _score(boards(), packet)


def project(report):
    # Only one row per held-out family may contribute. Replays are checks, not extra credit.
    if report["witnessDifferences"]:
        return []
    for arm in report["parity"].values():
        if not arm["after"]["same"] or not arm["after"]["exact"]:
            return []
    for split in SPLITS:
        rows = report["splits"][split]
        if (any(rows["regular"]["after"][k] for k in ("wrong", "unresolved", "missed", "regressions"))
                or rows["protection"]["after"]["refused"] != rows["protection"]["after"]["total"]):
            return []
    held = [r for r in report["records"] if r["variant"] == "typed" and r["split"] == "holdout"]
    positive = sum(r["expected"]["status"] != "all" for r in held)
    if len(held) != 8 or not 0 < positive < len(held):
        return []
    answers = [r["after"] for r in held]
    return [dict(cwe=1091, language="go", contract="explicit-finalization-go-integers",
                 positive=positive, negative=len(held) - positive,
                 positiveMissed=sum(a["queue"] == "FN" for a in answers),
                 negativeRetained=sum(a["queue"] == "FP" for a in answers),
                 unknown=sum(a["outcome"] == "unresolved" for a in answers))]


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key in packet["answers"]:
            jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end", "contract")})
            expected["before"][key], expected["after"][key] = packet["answers"][key]
            for group in (c["group"], "split-" + c["split"], "variant-" + c["variant"]):
                groups.setdefault(group, []).append(key)
    return jobs, expected, groups

class _Timer(cost.Comparison):
    def header(self, jobs, engine):
        sites = [{k: v for k, v in j.items() if k != "contract"} for j in jobs]
        base = super().header(sites, engine)
        return dict(base, jobsSha256=cost._digest(jobs), protocol="go-int-declarations-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, decisions = [], [], []
        for job in jobs:
            query = _request(job, arm)
            files = {job["file"]: job["source"]}
            start = perf_counter_ns()
            view = Inspector(files)
            first = view.decide(query)
            cold.append(perf_counter_ns() - start)
            decision = first.to_dict()
            start = perf_counter_ns()
            second = view.decide(query)
            repeat.append(perf_counter_ns() - start)
            _check(_json(second.to_dict()) == _json(decision), "inconsistent repeat")
            decisions.append([job["id"], decision])
            del view, first, second
        sample = dict(cold=cold, repeat=repeat, answersSha256=cost._digest(decisions), engineSha256=engine)
        cost._samples(sample, len(jobs))
        return sample, decisions


TIMER = _Timer(FACT, {"returns": "forwarded"}, {"returns": "forwarded", "declarations": "go-int"})
