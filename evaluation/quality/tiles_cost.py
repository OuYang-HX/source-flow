"""Paired sequence-state timings. Checksums detect corruption, not provenance."""
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector, Request

from .branch_cost import _check, _compact, _digest, _header, engine_digest
from .brush_cost import _PAIRS, _schedule, _summarize
from .visit_cost import _samples, _sha
from .visit_rotations import _rotate

_FACT = "sequence_state"


def _metadata(jobs, engine):
    _check(type(jobs) is list and all(type(j) is dict and type(j.get("contract")) is dict
                                      for j in jobs), "invalid contract jobs")
    sites = [{k: v for k, v in j.items() if k != "contract"} for j in jobs]
    header = _header(sites, _sha(engine), _PAIRS)
    contracts = {j["id"]: j["contract"] for j in jobs}
    return dict(header, jobsSha256=_digest(jobs), protocol="tiles-cyclic-floor-v1",
                fact=_FACT, contracts=dict(before=None, after=contracts), answersSha256={})


def _trial(jobs, arm, engine):
    cold, repeat, decisions = [], [], []
    for job in jobs:
        name = job["file"]
        sources = {name: job["source"]}
        args = name, job["start"], job["end"], _FACT
        request = Request(*args) if arm == "before" else Request(*args, job["contract"])
        start = perf_counter_ns()
        view = Inspector(sources)
        first = view.decide(request)
        cold.append(perf_counter_ns() - start)
        answer = _compact(first.to_dict())
        start = perf_counter_ns()
        second = view.decide(request)
        repeat.append(perf_counter_ns() - start)
        _check(answer == _compact(second.to_dict()), "different repeat")
        value = json.loads(answer)
        _check(type(value) is dict and value, "invalid decision")
        decisions.append([job["id"], value])
        del view, first, second
    sample = dict(cold=cold, repeat=repeat, answersSha256=_digest(decisions),
                  engineSha256=engine)
    _samples(sample, len(jobs))
    return sample, decisions


def measure(path, jobs):
    """Record fresh construction and first decision, then same-view repeat."""
    engine = engine_digest()
    data = _metadata(jobs, engine)
    answers, rows = data["answersSha256"], []
    for step in _schedule(len(jobs)):
        arm, offset = step["arm"], step["offset"]
        sample, decisions = _trial(_rotate(jobs, offset), arm, engine)
        digest = _digest(_rotate(decisions, -offset))
        _check(answers.setdefault(arm, digest) == digest, "different trial")
        rows.append(dict(step, **sample))
    _check(engine_digest() == engine and _digest(jobs) == data["jobsSha256"],
           "engine or jobs changed")
    data["rows"] = rows
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))
    return path


def summarize(path, jobs, expected, engine, groups):
    """Validate rotated decisions against independent full answers before grouping."""
    return _summarize(path, jobs, expected, groups, _metadata(jobs, engine))
