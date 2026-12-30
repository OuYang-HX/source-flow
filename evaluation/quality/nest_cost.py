"""Rotating timings for independent drawing lessons. Checksums do not authenticate runs."""
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
from time import perf_counter_ns

from jstring import Inspector, Request


_ROUNDS = 24
_MODES = ("cold", "repeat", "changed")


def engine_digest():
    from evaluation.cwe.replay import engine_digest as digest
    return digest()


def _compact(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def _digest(value):
    return sha256(_compact(value)).hexdigest()


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _header(jobs, engine):
    _check(type(engine) is str and re.fullmatch("[0-9a-f]{64}", engine), "invalid engine digest")
    _check(type(jobs) is list and jobs, "missing jobs")
    ids = set()
    fields = ("id", "file", "source")
    numbers = ("start", "end", "size", "maximum")
    for job in jobs:
        _check(type(job) is dict and set(job) == set(fields + numbers)
               and all(type(job[k]) is str and job[k] for k in fields)
               and all(type(job[k]) is int and job[k] >= 0 for k in numbers)
               and job["id"] not in ids, "invalid or duplicate job")
        ids.add(job["id"])
        start, end = job["start"], job["end"]
        source = job["source"].encode()
        _check(start < end <= len(source)
               and all(i == len(source) or source[i] & 192 != 128 for i in (start, end)),
               "invalid UTF-8 span")
    return dict(version=1, rounds=_ROUNDS, jobsSha256=_digest(jobs), engineSha256=engine)


def _schedule(count):
    for number in range(_ROUNDS):
        offset = number * count // _ROUNDS
        for position in range(count):
            yield number, position, (offset + position) % count


def _trial(job):
    name, size = job["file"], job["size"]
    sources = {name: job["source"]}
    args = (name, job["start"], job["end"], "loop_work")
    request = Request(*args, dict(size=size, maximum=job["maximum"]))
    modified = Request(*args, dict(size=0 if size else 1, maximum=job["maximum"]))
    start = perf_counter_ns()
    view = Inspector(sources)
    first = view.decide(request)
    cold = perf_counter_ns() - start
    original = _digest(first.to_dict())
    start = perf_counter_ns()
    second = view.decide(request)
    repeat = perf_counter_ns() - start
    again = _digest(second.to_dict())
    start = perf_counter_ns()
    third = view.decide(modified)
    changed = perf_counter_ns() - start
    _check(min(cold, repeat, changed) > 0, "invalid clock")
    return dict(ns=[cold, repeat, changed], answersSha256=[original, again, _digest(third.to_dict())])


def measure(path, jobs):
    """Create a canonical trace. Request creation and answer hashing are untimed."""
    header = _header(jobs, engine_digest())
    with Path(path).open("xb") as stream:
        rows = [dict(round=r, position=p, index=i, **_trial(jobs[i]))
                for r, p, i in _schedule(len(jobs))]
        stream.write(_compact(dict(header=header, rows=rows, rowsSha256=_digest(rows))))


def _stats(values):
    return dict(roundNs=values, medianNs=median(values), p95Ns=sorted(values)[22])


def summarize(path, jobs, expected, changed, engine, groups):
    """Verify every answer and sum by round. Groups are disjoint subsets of job IDs."""
    header = _header(jobs, engine)
    ids = {job["id"] for job in jobs}
    for answers in (expected, changed):
        _check(type(answers) is dict and set(answers) == ids
               and all(type(a) is dict for a in answers.values()), "invalid answer map")
    original = {k: _digest(v) for k, v in expected.items()}
    modified = {k: _digest(v) for k, v in changed.items()}
    _check(type(groups) is dict, "invalid groups")
    owners = {}
    for name, members in groups.items():
        _check(type(name) is str and name and name != "all"
               and type(members) is list and members, "invalid group")
        for key in members:
            _check(type(key) is str and key in ids and key not in owners, "invalid group member")
            owners[key] = name
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and type(data.get("rows")) is list, "missing rows")
    rows = data["rows"]
    _check(len(rows) == len(jobs) * _ROUNDS and
           raw == _compact(dict(header=header, rows=rows, rowsSha256=_digest(rows))),
           "invalid trace or header")
    totals = {g: {m: [0] * _ROUNDS for m in _MODES} for g in ("all", *groups)}
    for row, (r, p, i) in zip(rows, _schedule(len(jobs))):
        key = jobs[i]["id"]
        times = row.get("ns") if type(row) is dict else None
        _check(type(times) is list and len(times) == 3
               and all(type(t) is int and t > 0 for t in times), "invalid timing")
        wanted = dict(round=r, position=p, index=i, ns=times,
                      answersSha256=[original[key], original[key], modified[key]])
        _check(_compact(row) == _compact(wanted), "invalid schedule or answer")
        for mode, elapsed in zip(_MODES, times):
            totals["all"][mode][r] += elapsed
            if key in owners:
                totals[owners[key]][mode][r] += elapsed
    return {g: {m: _stats(v) for m, v in modes.items()} for g, modes in totals.items()}
