"""Paired timings for complete classroom snapshots. Checksums detect corruption only."""
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector, Request

from .branch_cost import _check, _compact, _digest, _header, engine_digest
from .brush_cost import _FACT, _PAIRS, _schedule, _summarize
from .visit_cost import _samples, _sha
from .visit_rotations import _rotate


_FIELDS = {"file", "source", "start", "end"}
_BASE = dict(members="declared", loops="structured", integers="java32")


def _contract(job, arm):
    options = _BASE.copy()
    if arm == "after":
        options["providers"] = [{k: p[k] for k in ("file", "start", "end")}
                                for p in job["providers"]]
    return options


def _metadata(jobs, engine):
    _check(type(jobs) is list and jobs, "missing jobs")
    consumers = []
    for job in jobs:
        _check(type(job) is dict and set(job) == _FIELDS | {"id", "providers"},
               "invalid job")
        providers = job["providers"]
        _check(type(providers) is list and 1 <= len(providers) <= 2 and
               all(type(p) is dict and set(p) == _FIELDS for p in providers),
               "invalid providers")
        consumers.append({k: v for k, v in job.items() if k != "providers"})
        # File keys must be unique within each snapshot. Reuse UTF-8 checks.
        _header([dict({k: item[k] for k in _FIELDS}, id=item["file"])
                 for item in [job, *providers]], engine, _PAIRS)
    header = _header(consumers, _sha(engine), _PAIRS)
    contracts = {arm: [_contract(job, arm) for job in jobs] for arm in ("before", "after")}
    return dict(header, jobsSha256=_digest(jobs), protocol="chalk-cyclic-floor-v1",
                fact=_FACT, contracts=contracts, answersSha256={})


def _trial(jobs, arm, engine):
    cold, repeat, decisions = [], [], []
    for job in jobs:
        sources = {item["file"]: item["source"] for item in [job, *job["providers"]]}
        request = Request(job["file"], job["start"], job["end"], _FACT, _contract(job, arm))
        start = perf_counter_ns()
        view = Inspector(sources)
        first = view.decide(request)
        elapsed = perf_counter_ns() - start
        cold.append(elapsed)
        answer = _compact(first.to_dict())
        start = perf_counter_ns()
        second = view.decide(request)
        elapsed = perf_counter_ns() - start
        repeat.append(elapsed)
        _check(answer == _compact(second.to_dict()), "different repeat")
        decisions.append([job["id"], json.loads(answer)])
        del view, first, second
    sample = dict(cold=cold, repeat=repeat, answersSha256=_digest(decisions),
                  engineSha256=engine)
    _samples(sample, len(jobs))
    return sample, decisions


def measure(path, jobs):
    """Record 24 alternating pairs without overwriting existing evidence."""
    engine = engine_digest()
    data = _metadata(jobs, engine)
    answers, rows = data["answersSha256"], []
    for step in _schedule(len(jobs)):
        arm, offset = step["arm"], step["offset"]
        sample, decisions = _trial(_rotate(jobs, offset), arm, engine)
        digest = _digest(_rotate(decisions, -offset))
        _check(answers.setdefault(arm, digest) == digest, "different trial")
        rows.append(dict(step, **sample))
    _check(engine_digest() == engine, "engine changed")
    data["rows"] = rows
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))
    return path


def summarize(path, jobs, expected, engine, groups):
    """Check every ordered decision digest and restore the original group order."""
    return _summarize(path, jobs, expected, groups, _metadata(jobs, engine))
