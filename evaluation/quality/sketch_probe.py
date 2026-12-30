"""Paired PR decisions at independently registered, inert drawing positions."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from time import perf_counter_ns

from jstring.review import review
from jstring.review_context import context_pages
from . import axis_probe, fact_cost as cost, finite_positions
from .replay import _check, _json
from .scaling import HERE, digest

ROOT = HERE / "results" / "sketch"
GENERATOR = "e0fc0c10817d1ee040b4336b56ebd55268c9c3f83e207f39421423be1d3c20c3"
REGISTERED = "99ac2a01b551c3fdb7434def4e125a51415fddff6a740e010eebd2a8e7eab445"
CASES = "a0273f92116e0bb7f634095f15d90a954094ec6d7fc80323ee8515d4f3fafd6e"
FACT = "argument_sources"
OPTIONS = {"returns": "parameters"}
RULES = axis_probe.RULES
_KINDS = {"same": "unchanged", "move": "unchanged", "redirect": "impacted", "opaque": "unresolved"}
_SIDES = ("before", "after")
_LABEL = "@match"


def boards():
    from . import sketch_cases
    path = HERE / "results" / "sketch_cases" / "registration.json"
    _check(digest(HERE / "sketch_cases.py") == GENERATOR and digest(path) == REGISTERED,
           "different generator or registration")
    rows = sketch_cases.cases()
    raw = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    _check(sha256(raw).hexdigest() == CASES, "different cases")
    _check(len(rows) == len({r["id"] for r in rows}) == 240, "unexpected size")
    _check(Counter((r["language"], r["split"], r["kind"]) for r in rows) ==
           {(language, split, kind): count for language in axis_probe.LANGUAGES
            for split, count in (("calibration", 4), ("heldout", 2)) for kind in _KINDS},
           "different population")
    groups = defaultdict(list)
    for row in rows:
        groups[row["language"], row["family"]].append(row)
    _check(len(groups) == 60 and all(len({r["split"] for r in family}) == 1 and
           Counter(r["kind"] for r in family) == Counter(_KINDS.keys()) for family in groups.values()),
           "family leakage")
    return rows


def _span(c, side):
    start = c[side].encode().rindex(b"picked")
    return [start, start+6]


def _points(cases, binary):
    batch = [dict(id=c["id"]+"/"+s, language=c["language"], source=c[s]) for c in cases for s in _SIDES]
    points = axis_probe._points(batch, binary)
    return {c["id"]: {s: points[c["id"]+"/"+s] for s in _SIDES} for c in cases}


def _located(c, points):
    return all(_span(c, s) in points[c["id"]][s] for s in _SIDES)


def _job(c):
    # A minimal representation of the verified whole identifier. For
    # comparison with the earlier API wrap that same range as a capture.
    path = c["file"]
    sources, rows = {}, {}
    for side in _SIDES:
        a, b = _span(c, side)
        sources[side] = {path: c[side].encode()}
        piece = dict(range=dict(byteOffset=dict(start=a, end=b)), text=c[side].encode()[a:b].decode())
        rows[side] = [dict(piece, file=path, ruleId="read-"+path.rsplit(".", 1)[-1],
                           metaVariables=dict(single={_LABEL: piece}))]
    return dict(before=sources["before"], after=sources["after"], before_records=rows["before"],
                after_records=rows["after"], facts=FACT)


def _run(c, enabled, *, whole=False, pending=False):
    job = _job(c)
    if whole:
        job["whole_match"] = True
        for key in ("before_records", "after_records"):
            del job[key][0]["metaVariables"]
    else:
        job["captures"] = _LABEL
    if enabled:
        job["contract"] = OPTIONS
    return review(**job, pending_only=pending)


def _capture(cases, points, *, baseline=False):
    answers = {}
    for c in cases:
        if not _located(c, points):
            continue
        reports = []
        for enabled in ([False] if baseline else [False, True]):
            full = _run(c, enabled)
            if not baseline:
                whole = _run(c, enabled, whole=True)
                brief = _run(c, enabled, whole=True, pending=True)
                expected = dict(full, items=[p for p in full["items"] if p["needsReview"]], pendingOnly=True)
                _check(whole == full and brief == expected and list(context_pages(full)) ==
                       list(context_pages(brief)), "different review or context")
            reports.append(full)
        answers[c["id"]] = reports
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, _points(cases, binary), baseline=baseline)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def _observe(c, report):
    if report is None:
        return "missed"
    item, = report["items"]
    status = item["status"]
    _check(not report["mappingLimited"] and not report["sourceErrors"] and report["mode"] == "paired"
           and item["capture"] == _LABEL and item["file"] == c["file"]
           and item["needsReview"] == (status != "unchanged")
           and report["summary"] == dict(total=1, byStatus={status: 1},
                                          needsReview=int(item["needsReview"])), "review mismatch")
    for side in _SIDES:
        offset = item[side]["byteOffset"]
        _check([offset["start"], offset["end"]] == _span(c, side), "changed selection")
        if not item[side]["facts"][FACT]["complete"]:
            _check(status != "unchanged", "incomplete fact suppressed")
    return status


def _counts(rows, arm):
    counts = dict(total=len(rows), exact=0, tp=0, tn=0, fp=0, fn=0, missed=0,
                  pending=0, unresolved=0, unexpected=0, unsafeSuppression=0, regressions=0)
    for row in rows:
        expected, status = row["expected"], row[arm]
        counts["missed"] += status == "missed"
        counts["exact"] += status == expected
        counts["unresolved"] += status == "unresolved"
        counts["unexpected"] += status not in (expected, "unresolved", "missed")
        pending = status not in ("unchanged", "missed")
        counts["pending"] += pending
        wanted = expected != "unchanged"
        counts["unsafeSuppression"] += wanted and status == "unchanged"
        counts["regressions"] += row["before"] == expected and status != expected
        key = ("tp" if pending else "fn") if wanted else ("fp" if pending else "tn")
        counts[key] += 1
    return counts


def _summary(rows):
    return {arm: _counts(rows, arm) for arm in _SIDES}


def _score(cases, packet):
    points = packet["anchors"]
    _check(points.keys() == {c["id"] for c in cases} and
           packet["answers"].keys() == {c["id"] for c in cases if _located(c, points)},
           "different denominator")
    rows = []
    for c in cases:
        a, b = packet["answers"].get(c["id"], [None, None])
        rows.append(dict(id=c["id"], split=c["split"], language=c["language"], kind=c["kind"],
                         expected=_KINDS[c["kind"]], before=_observe(c, a), after=_observe(c, b)))
    groups = {key: {v: _summary([r for r in rows if r[key] == v]) for v in sorted({r[key] for r in rows})}
              for key in ("split", "language", "kind")}
    return dict(positions=sum(len(v[s]) for v in points.values() for s in _SIDES),
                targets=2*len(cases), total=_summary(rows), groups=groups, rows=rows)


def score(packet):
    cases = boards()
    _check(_points(cases, None) == packet["anchors"], "different identifier positions")
    return _score(cases, packet)


class _Pairs(cost.Comparison):
    def header(self, jobs, engine):
        frames = []
        for job in jobs:
            start, end = _span(job, "after")
            frames.append(dict(id=job["id"], file=job["file"], source=job["after"], start=start, end=end))
        return dict(super().header(frames, engine), protocol="paired-record-full-pending-v1",
                    jobsSha256=cost._digest(jobs))

    def trial(self, jobs, arm, engine):
        cold, repeat, outputs = [], [], []
        for job in jobs:
            inputs = _job(job)
            inputs["captures"] = _LABEL
            if arm == "after":
                inputs["contract"] = self.after
            start = perf_counter_ns()
            full = review(**inputs)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            reduced = review(**inputs, pending_only=True)
            repeat.append(perf_counter_ns() - start)
            expected = dict(full, items=[i for i in full["items"] if i["needsReview"]], pendingOnly=True)
            _check(reduced == expected, "changed pending answer")
            outputs.append([job["id"], dict(sha256=cost._digest(full))])
        return dict(cold=cold, repeat=repeat, answersSha256=cost._digest(outputs),
                    engineSha256=engine), outputs


TIMER = _Pairs(FACT, None, OPTIONS)


def workload(packet):
    jobs = []
    expected = {arm: {} for arm in _SIDES}
    groups = defaultdict(list)
    for c in boards():
        name = c["id"]
        if name not in packet["answers"]:
            continue
        jobs.append({k: c[k] for k in ("id", "file", "before", "after")})
        groups["protection" if c["kind"] == "opaque" else "regular"].append(name)
        groups[c["split"]].append(name)
        groups[c["kind"]].append(name)
        for arm, report in zip(_SIDES, packet["answers"][name], strict=True):
            expected[arm][name] = dict(sha256=cost._digest(report))
    return jobs, expected, dict(groups)
