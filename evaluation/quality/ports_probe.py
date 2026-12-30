"""Assess sets of declared drawing components. Roles come from the exercise, never from names."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from jstring.architecture import Architecture
from . import brush_cost, chapter_probe as base, fact_cost as cost, paired_questions as paired
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json

HASHES = {
    "generator": "7f41ad42012b6d8bc9019fe663754ed8cc1e972e9a6123c32be99aaa5944191f",
    "registration": "570bb867d61fc343d5f087696083dfde39f03e1ed11ef5c34076e1a7f0c6089e",
    "cases": "ff681bde25f6771f7d50186286e9da370214e416944d9eb3a8f275cf4e234224",
    "size": 88
}
MODELS = {"platform": (1103, "declared-nonportable-drawing-components"),
          "support": (1104, "declared-unmaintained-drawing-components")}
ARMS = ("direct", "before", "after")
RULES, LANGUAGES = base.RULES, base.LANGUAGES


def boards():
    rows = paired.registered("ports", HASHES)
    _check(Counter((r["language"], r["model"], r["split"], r["group"], r["expected"]) for r in rows) ==
           {(lang, model, split, group, label): count for lang in LANGUAGES for model in MODELS
            for split in paired.SPLITS for group, labels, count in
            (("regular", ("all", "some", "none"), 3), ("protection", ("unknown",), 2))
            for label in labels}, "different component groups")
    _check(len({r["family"] for r in rows}) == 44 and len({(r["family"], r["language"]) for r in rows}) == 88,
           "different drawing families")
    cases = []
    for c in rows:
        file, op, numbers = c["file"], c["components"], c["rows"]
        _check(2 <= len(op) <= 4 and len(set(map(tuple, op))) == len(op) and c["entry"] not in op,
               "invalid component declaration")
        if c["group"] == "regular":
            count = 1 << c["inputs"]
            _check(len(numbers) == len(op) and all(nums == sorted(set(nums)) and
                   all(type(n) is int and 0 <= n < count for n in nums) for nums in numbers),
                   "different row domain")
            union = set().union(*numbers)
            _check(c["expected"] == ("none" if not union else "all" if len(union) == count else "some"),
                   "different coverage")
        else:
            _check(numbers is None, "unexpected component answer")
        cases.append(dict(c, caller=[file, *c["entry"]], targets=[[file, *p] for p in op],
                          sources={file: c["source"]}))
    return cases


def _located(c, points):
    return all(p in points[c["id"]] for p in [c["caller"], *c["targets"]])


def _job(c):
    return {k: c[k] for k in ("id", "caller", "targets", "sources")}


def _queries(job, arm):
    # Only declared terminal identities. The model label and all answers are absent.
    options = dict(version=1, caller=job["caller"])
    if arm == "direct":
        return [dict(options, kind="resource-sites", operations=job["targets"],
                     resource=job["caller"][0], maximum=0)]
    if arm == "before":
        return [dict(options, kind="required-calls", component=ref) for ref in job["targets"]]
    return [dict(options, kind="component-paths", targets=job["targets"])]


def _ask(view, queries):
    return [base._ask(view, query) for query in queries]


def capture(binary, *, baseline=False):
    cases = boards()
    points = base._points(cases, binary)
    answers = {}
    for c in cases:
        if _located(c, points):
            job = _job(c)
            view = Architecture(Inspector(job["sources"]))
            arms = ARMS[:2] if baseline else ARMS
            questions = [_queries(job, arm) for arm in arms]
            outputs = [_ask(view, qs) for qs in questions]
            reverse = [_ask(view, qs) for qs in reversed(questions)]
            fresh = [_ask(Architecture(Inspector(job["sources"])), qs) for qs in questions]
            _check(_json(outputs) == _json(reverse[::-1]) == _json(fresh), "different call order")
            answers[c["id"]] = outputs
    return dict(anchors=points, answers=answers)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={key: rows[:2] for key, rows in packet["answers"].items()})


def _ref(record):
    byte = record["byteOffset"]
    return [record["file"], byte["start"], byte["end"]]


def _members(c, responses, arm, anchors):
    targets = c["targets"]
    size = 1 << c["inputs"]
    actual = {}
    for i, data in enumerate(responses):
        _check(data["inputs"] == size and data["assumptions"] and not data["reasons"],
               "unexpected call assumptions")
        if arm == "before":
            selected = [targets[i]]
            members = [(targets[i], data["requiredRows"])]
            _check(data["check"] == "required-calls", "different single query")
        else:
            selected = sorted(targets)
            members = [(_ref(m["target"]), m["rows"]) for m in data["members"]]
            _check(data["check"] == "component-paths" and [m[0] for m in members] == selected,
                   "different terminal declarations")
        seen = {tuple(row): set() for row in selected}
        for site in data["sites"]:
            caller, callee, pos = _ref(site["caller"]), _ref(site["target"]), _ref(site)
            _check(caller in anchors and callee in anchors and caller[0] == pos[0] and
                   caller[1] <= pos[1] < pos[2] <= caller[2], "invalid component position")
            rows = site["rows"]
            _check(rows and rows == sorted(set(rows)) and all(type(r) is int and 0 <= r < size for r in rows),
                   "invalid site coverage")
            if callee in selected:
                seen[tuple(callee)].update(rows)
            else:
                _check(arm == "before", "unexpected helper in projected positions")
        for target, nums in members:
            _check(_json(sorted(seen[tuple(target)])) == _json(nums), "site and member disagree")
            actual[tuple(target)] = nums
        union = sorted(set().union(*seen.values()))
        result = "none" if not union else "all" if len(union) == size else "some"
        deviation = (result == "all") if arm == "before" else bool(union)
        _check(data["comparison"] == result and data["observed"] == len(union)
               and (arm == "before" or data["rows"] == union)
               and data["status"] == ("deviation" if deviation else "conforms"), "inconsistent status")
    return [actual[tuple(t)] for t in targets]


def _observe(c, responses, arm, anchors):
    _check(len(responses) == (len(c["targets"]) if arm == "before" else 1), "incomplete component answers")
    for entry in responses:
        _check(entry["status"] in {"deviation", "conforms", "unknown"} and
               (entry["complete"] or entry["reasons"]), "unexplained component status")
    unknown = any(not entry["complete"] for entry in responses)
    if c["group"] == "protection":
        return dict(sent=unknown or any(x["status"] == "deviation" for x in responses),
                    outcome="refused" if unknown and all(x["status"] == "unknown" for x in responses)
                    else "failed")
    if unknown:
        return dict(sent=True, outcome="unknown")
    if arm == "direct":
        sent = responses[0]["status"] == "deviation"
        match = sent == (c["expected"] != "none")
    else:
        actual = _members(c, responses, arm, anchors)
        sent = any(actual)
        match = _json(actual) == _json(c["rows"])
    return dict(sent=sent, outcome="exact" if match else "wrong")


def score(packet):
    cases = boards()
    anchors, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(anchors) == _json(base._points(cases)),
           "different declaration positions")
    _check(set(answers) == {c["id"] for c in cases if _located(c, anchors)}, "missing component questions")
    return paired.report(cases, anchors, answers, _observe, lambda c: c["expected"] in ("all", "some"), ARMS)


def project(report):
    result = []
    for model, (cwe, contract) in MODELS.items():
        for lang in sorted(LANGUAGES):
            selected = [r for r in report["records"] if r["language"] == lang and r["model"] == model]
            all_rows = paired.summary(selected)
            if (all_rows["after"]["exact"] != 18 or all_rows["after"]["refused"] != 4
                    or all_rows["regressions"]):
                continue
            held = paired.summary([r for r in selected if r["split"] == "heldout"])["after"]
            if (held["TP"], held["TN"]) == (6, 3):
                result.append(dict(cwe=cwe, language=lang, contract=contract, positive=6, negative=3,
                                   positiveMissed=0, negativeRetained=0, unknown=0))
    return result


def workload(packet):
    return paired.workload(boards(), packet["answers"], _job, first=1, last=2)


class _Timer(base._Timer):
    def header(self, jobs, engine):
        return dict(super().header(jobs, engine), protocol="multiple-terminals-v1")

    def summarize(self, path, jobs, expected, engine, groups):
        """Check arrays of single-target answers against the original, unwrapped trial digests."""
        header = self.header(jobs, engine)
        ids = [j["id"] for j in jobs]
        indexes = {key: i for i, key in enumerate(ids)}
        _check(type(expected) is dict and set(expected) == {"before", "after"}, "wrong arms")
        decisions = {}
        for arm, values in expected.items():
            _check(type(values) is dict and values.keys() == indexes.keys(), "different jobs")
            for job in jobs:
                seq = values[job["id"]]
                count = len(job["targets"]) if arm == "before" else 1
                _check(type(seq) is list and len(seq) == count and all(type(r) is dict and r for r in seq),
                       "incomplete target answers")
            decisions[arm] = [[k, values[k]] for k in ids]
            header["answersSha256"][arm] = cost._digest(decisions[arm])
        raw = Path(path).read_bytes()
        packet = json.loads(raw)
        _check(type(packet) is dict and raw == cost._compact(packet), "noncanonical trial")
        _check(packet.pop("checksum", None) == cost._digest(packet), "bad checksum")
        rows = packet.pop("rows", None)
        _check(cost._compact(packet) == cost._compact(header), "changed timing header")
        schedule = list(cost._schedule(len(jobs)))
        _check(type(rows) is list and len(rows) == len(schedule), "wrong trial count")
        for row, step in zip(rows, schedule, strict=True):
            _check(type(row) is dict and cost._compact({k: row.get(k) for k in step}) == cost._compact(step),
                   "wrong rotation")
            sample = {k: v for k, v in row.items() if k not in step}
            ordered = cost._rotate(decisions[step["arm"]], step["offset"])
            _check(cost._samples(sample, len(ids)) == (engine, cost._digest(ordered)), "wrong batch or engine")
            for mode in ("cold", "repeat"):
                row[mode] = cost._rotate(row[mode], -step["offset"])
        _check(type(groups) is dict and "all" not in groups, "invalid subsets")
        results = dict(all=brush_cost._group(rows, range(len(ids))))
        for key, subset in groups.items():
            _check(type(key) is str and key and type(subset) is list and subset and
                   all(type(k) is str and k in indexes for k in subset) and len(set(subset)) == len(subset),
                   "invalid subset")
            results[key] = brush_cost._group(rows, [indexes[k] for k in subset])
        return dict(header, jobs=len(ids), rawSha256=sha256(raw).hexdigest(), groups=results)

    def trial(self, jobs, arm, engine):
        cold, repeat, decisions = [], [], []
        for job in jobs:
            options = _queries(job, arm)
            start = perf_counter_ns()
            view = Architecture(Inspector(job["sources"]))
            first = _ask(view, options)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            again = _ask(view, options)
            repeat.append(perf_counter_ns() - start)
            _check(_json(first) == _json(again), "different repeated query")
            decisions.append([job["id"], first])
            del view, first, again
        sample = dict(cold=cold, repeat=repeat, answersSha256=cost._digest(decisions), engineSha256=engine)
        cost._samples(sample, len(jobs))
        return sample, decisions


TIMER = _Timer("architecture", {"kind": "required-calls"}, {"kind": "component-paths"})
