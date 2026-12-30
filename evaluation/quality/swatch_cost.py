"""Paired timings with identical explicit sources, including all class bindings."""
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector, Request

from .branch_cost import _check, _compact, _digest, engine_digest
from .brush_cost import _FACT, _schedule, _summarize, _PAIRS
from .chalk_cost import _BASE
from .visit_cost import _samples, _sha
from .visit_rotations import _rotate


def contract(job, arm):
    base = dict(_BASE)
    if arm == "before" or not job["providers"]:
        return base

    def anchors(key):
        return [{k: row[k] for k in ("file", "start", "end")} for row in job[key]]

    return dict(base, projection="constants", providers=anchors("providers"), parents=anchors("parents"))


def _metadata(jobs, engine):
    _check(type(jobs) is list and jobs and len({r["id"] for r in jobs}) == len(jobs), "duplicate job")
    for row in jobs:
        _check(row.keys() == {"id", "file", "sha256", "start", "end", "providers", "parents"}
               and type(row["id"]) is str and row["id"], "invalid job")
        seen = set()
        for k in ("providers", "parents"):
            _check(type(row[k]) is list and len(row[k]) <= 4, "malformed class list")
        for f in [row, *row["providers"], *row["parents"]]:
            _check(type(f["file"]) is str and f["file"] and f["file"] not in seen and
                   type(f["start"]) is type(f["end"]) is int and 0 <= f["start"] < f["end"]
                   and _sha(f["sha256"]), "invalid selection")
            seen.add(f["file"])
    return dict(version=1, protocol="classroom-constants-v1", jobsSha256=_digest(jobs), fact=_FACT,
                pairs=_PAIRS, engineSha256=_sha(engine), answersSha256={},
                queriesSha256=_digest([[contract(j, k) for j in jobs] for k in ("before", "after")]))


def verify(jobs, files):
    _check(set(files) == {r["id"] for r in jobs}, "different source inventory")
    for row in jobs:
        data = files[row["id"]]
        sources = [row, *row["providers"], *row["parents"]]
        _check(set(data) == {file["file"] for file in sources}, "missing binding")
        for file in sources:
            raw = data[file["file"]].encode()
            _check(sha256(raw).hexdigest() == file["sha256"] and file["end"] <= len(raw) and
                   all(i == len(raw) or raw[i] & 192 != 128 for i in (file["start"], file["end"])),
                   "different source or UTF-8 selection")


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
    verify(jobs, files)
    answers, rows = {}, []
    for step in _schedule(len(jobs)):
        arm, offset = step["arm"], step["offset"]
        sample, decisions = _trial(_rotate(jobs, offset), files, arm, engine)
        digest = _digest(_rotate(decisions, -offset))
        _check(answers.setdefault(arm, digest) == digest, "trial drift")
        rows.append(dict(step, **sample))
    verify(jobs, files)
    _check(packet == _metadata(jobs, engine_digest()), "engine or workload changed")
    packet.update(answersSha256=answers, rows=rows)
    packet["checksum"] = _digest(packet)
    with Path(path).open("xb") as stream:
        stream.write(_compact(packet))
    return path


def summarize(path, jobs, expected, engine, groups):
    return _summarize(path, jobs, expected, groups, _metadata(jobs, engine))
