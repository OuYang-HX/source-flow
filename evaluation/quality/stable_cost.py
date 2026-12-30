"""Paired source-only timings. Hashes check consistency, not producer authenticity."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from jstring import Inspector, Request
from evaluation.cwe.replay import engine_digest
from .replay import _json


_FACTS = ("inferred_constraints", "stable_constraints")


def _digest(value):
    return sha256(_json(value)).hexdigest()


def _compact(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _header(jobs, engine, pairs):
    ids = [job["id"] for job in jobs]
    _check(ids and len(set(ids)) == len(ids), "empty or duplicate jobs")
    _check(type(pairs) is int and pairs > 0 and pairs % 2 == 0, "need balanced pairs")
    return dict(version=1, jobsSha256=_digest(jobs), engineSha256=engine, pairs=pairs)


def _schedule(pairs):
    for pair in range(pairs):
        for fact in (_FACTS[::-1] if pair % 2 else _FACTS):
            yield pair, fact


def _trial(jobs, fact):
    cold, repeat, answers = [], [], []
    for job in jobs:
        name = job["file"]
        request = Request(name, job["start"], job["end"], fact)
        sources = {name: job["source"]}
        start = perf_counter_ns()
        view = Inspector(sources)
        first = view.decide(request)
        elapsed = perf_counter_ns() - start
        start = perf_counter_ns()
        second = view.decide(request)
        again = perf_counter_ns() - start
        _check(elapsed > 0 and again > 0, "invalid clock")
        answer = first.to_dict()
        _check(_json(answer) == _json(second.to_dict()), "different repeat")
        answers.append([job["id"], answer])
        cold.append(elapsed)
        repeat.append(again)
        del view, first, second
    return dict(cold=cold, repeat=repeat, answersSha256=_digest(answers))


def measure(out: Path, jobs: list[dict], *, pairs=24):
    """Write compact JSON to a new file. Requests and serialization are untimed."""
    data = _header(jobs, engine_digest(), pairs)
    rows = []
    first = {}
    for pair, fact in _schedule(pairs):
        row = _trial(jobs, fact)
        digest = row["answersSha256"]
        _check(first.setdefault(fact, digest) == digest, "different trial")
        rows.append(dict(pair=pair, fact=fact, **row))
    data.update(rows=rows, answersSha256=first)
    data["checksum"] = sha256(_compact(data)).hexdigest()
    with out.open("xb") as stream:
        stream.write(_compact(data))
    return out


def _group(rows, indices, matched):
    result = dict(count=len(indices))
    for mode in ("cold", "repeat"):
        old, new = ([sum(row[mode][i] for i in indices)
                     for row in rows if row["fact"] == fact] for fact in _FACTS)
        result[mode] = dict(oldNs=old, newNs=new)
        if matched and indices:
            result[mode]["medianNewOverOld"] = median(b / a for a, b in zip(old, new))
    return result


def summarize(file: Path, jobs: list[dict], expected: dict, engine: str):
    """Validate production evidence against independently supplied complete decisions."""
    return _summarize(file, jobs, expected, engine, pairs=24)


def _summarize(file, jobs, expected, engine, *, pairs):
    header = _header(jobs, engine, pairs)
    ids = [job["id"] for job in jobs]
    _check(set(expected) == set(ids) and all(set(expected[k]) == set(_FACTS) for k in ids),
           "wrong answer inventory")
    answers = {f: _digest([[k, expected[k][f]] for k in ids]) for f in _FACTS}
    raw = file.read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and raw == _compact(data), "noncanonical evidence")
    checksum = data.pop("checksum", None)
    _check(checksum == sha256(_compact(data)).hexdigest(), "bad checksum")
    rows = data.pop("rows", None)
    _check(_compact(data) == _compact(dict(header, answersSha256=answers)), "wrong metadata")
    _check(type(rows) is list and len(rows) == 2 * pairs, "wrong trial count")
    for row, (pair, fact) in zip(rows, _schedule(pairs)):
        _check(type(row) is dict and set(row) == {"pair", "fact", "answersSha256", "cold", "repeat"}
               and type(row["pair"]) is int and row["pair"] == pair and row["fact"] == fact
               and row["answersSha256"] == answers[fact], "wrong trial or answer")
        for mode in ("cold", "repeat"):
            ns = row[mode]
            _check(type(ns) is list and len(ns) == len(ids)
                   and all(type(n) is int and 0 < n < 2**63 for n in ns), "bad timing")
    matched = {i for i, k in enumerate(ids)
               if all(expected[k][f]["reason"] == "solved" for f in _FACTS)}
    indices = set(range(len(ids)))
    groups = dict(all=_group(rows, indices, False), solvedBoth=_group(rows, matched, True),
                  other=_group(rows, indices - matched, False))
    return dict(data, jobs=len(ids), rawSha256=sha256(raw).hexdigest(), groups=groups)
