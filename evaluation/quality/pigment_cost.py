"""Paired query costs on the exact sources in the declaration experiment."""
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector, Request

from . import swatch_cost as constants
from .branch_cost import _check, _compact, _digest, engine_digest
from .brush_cost import _FACT, _schedule, _summarize
from .visit_cost import _samples
from .visit_rotations import _rotate


def contract(job, arm):
    _check(arm in {"before", "after"}, "unknown choice")
    options = constants.contract(job, "after")
    if arm == "after" and not job["providers"]:
        options["members"] = "nonvirtual"
    return options


def _metadata(jobs, engine):
    header = constants._metadata(jobs, engine)
    return dict(header, protocol="classroom-nonvirtual-v1",
                queriesSha256=_digest([[contract(j, k) for j in jobs] for k in ("before", "after")]))


def _trial(jobs, files, arm, engine):
    cold, repeat, decisions = [], [], []
    for job in jobs:
        key = job["id"]
        sources = files[key]
        req = Request(job["file"], job["start"], job["end"], _FACT, contract(job, arm))
        start = perf_counter_ns()
        inspector = Inspector(sources)
        first = inspector.decide(req)
        cold.append(perf_counter_ns() - start)
        answer = first.to_dict()
        start = perf_counter_ns()
        second = inspector.decide(req)
        repeat.append(perf_counter_ns() - start)
        _check(_compact(second.to_dict()) == _compact(answer), "inconsistent decision")
        decisions.append([key, answer])
        del inspector, first, second
    sample = dict(cold=cold, repeat=repeat, answersSha256=_digest(decisions), engineSha256=engine)
    _samples(sample, len(jobs))
    return sample, decisions


def measure(path, jobs, files):
    engine = engine_digest()
    packet = _metadata(jobs, engine)
    constants.verify(jobs, files)
    answers, rows = {}, []
    for step in _schedule(len(jobs)):
        arm, offset = step["arm"], step["offset"]
        sample, decisions = _trial(_rotate(jobs, offset), files, arm, engine)
        digest = _digest(_rotate(decisions, -offset))
        _check(answers.setdefault(arm, digest) == digest, "trial drift")
        rows.append(dict(step, **sample))
    constants.verify(jobs, files)
    _check(packet == _metadata(jobs, engine_digest()), "engine or workload changed")
    packet.update(answersSha256=answers, rows=rows)
    packet["checksum"] = _digest(packet)
    with Path(path).open("xb") as stream:
        stream.write(_compact(packet))
    return path


def summarize(path, jobs, expected, engine, groups):
    return _summarize(path, jobs, expected, groups, _metadata(jobs, engine))
