"""Rotating paired classroom timings. Checksums detect changes, not provenance."""
import json
from pathlib import Path
from statistics import median

from evaluation.quality.branch_cost import (
    _check, _compact, _digest, _header, _trial, engine_digest,
)

_FACTS = ("state", "sequence_state")
_PAIRS = 24
_MODES = ("cold", "repeat")


def _schedule(jobs):
    for pair in range(_PAIRS):
        offset = pair * len(jobs) // _PAIRS
        ordered = jobs[offset:] + jobs[:offset]
        for fact in (_FACTS[::-1] if pair % 2 else _FACTS):
            yield pair, offset, fact, ordered


def measure(path: Path, jobs: list[dict]):
    """Store timings in rotated order. The original inventory is bound by jobsSha256."""
    data = _header(jobs, engine_digest(), _PAIRS)
    rows = []
    for pair, offset, fact, ordered in _schedule(jobs):
        rows.append(dict(pair=pair, offset=offset, fact=fact, **_trial(ordered, fact)))
    data["rows"] = rows
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))
    return path


def _validated_rows(path, jobs, expected, header):
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and raw == _compact(data), "noncanonical evidence")
    _check(data.pop("checksum", None) == _digest(data), "bad checksum")
    rows = data.pop("rows", None)
    _check(_compact(data) == _compact(header), "wrong metadata")
    _check(type(rows) is list and len(rows) == 2 * _PAIRS, "wrong trial count")
    fields = {"pair", "offset", "fact", "answersSha256", *_MODES}
    for row, (pair, offset, fact, ordered) in zip(rows, _schedule(jobs)):
        _check(type(row) is dict and set(row) == fields
               and type(row["pair"]) is type(row["offset"]) is int
               and (row["pair"], row["offset"], row["fact"]) == (pair, offset, fact),
               "wrong trial")
        answers = [[job["id"], expected[job["id"]][fact]] for job in ordered]
        _check(row["answersSha256"] == _digest(answers), "wrong answers")
        for mode in _MODES:
            ns = row[mode]
            _check(type(ns) is list and len(ns) == len(jobs)
                   and all(type(n) is int and 0 < n < 2**63 for n in ns), "bad timing")
            # Restore inventory order only after verifying the rotated answer digest.
            row[mode] = ns[-offset:] + ns[:-offset]
    return rows


def _stats(rows, indices, mode):
    """Nearest-rank p95. Empty groups have zero totals and no defined ratio."""
    state, sequence = ([sum(row[mode][i] for i in indices)
                        for row in rows if row["fact"] == fact] for fact in _FACTS)
    rank = (95 * _PAIRS + 99) // 100 - 1
    return dict(state=state, sequence_state=sequence,
                stateMedianNs=median(state), sequenceMedianNs=median(sequence),
                stateP95Ns=sorted(state)[rank], sequenceP95Ns=sorted(sequence)[rank],
                medianRatio=median(b / a for a, b in zip(state, sequence)) if indices else None)


def summarize(path: Path, jobs: list[dict], expected: dict, engine: str, groups: dict):
    """Verify all pairs against complete decisions and aggregate named groups of job IDs."""
    header = _header(jobs, engine, _PAIRS)
    positions = {job["id"]: i for i, job in enumerate(jobs)}
    _check(type(engine) is str and bool(engine), "invalid engine")
    _check(type(expected) is dict and expected.keys() == positions.keys()
           and all(type(entry) is dict and set(entry) == set(_FACTS)
                   and all(type(answer) is dict for answer in entry.values())
                   for entry in expected.values()), "wrong answer inventory")
    _check(type(groups) is dict and "all" not in groups, "invalid groups")
    indices = {"all": list(positions.values())}
    for name, members in groups.items():
        _check(type(name) is str and name and type(members) in (list, tuple, set, frozenset)
               and all(type(k) is str and k in positions for k in members)
               and len(set(members)) == len(members), "invalid group")
        indices[name] = [positions[k] for k in members]
    rows = _validated_rows(path, jobs, expected, header)
    return {name: {mode: _stats(rows, subset, mode) for mode in _MODES}
            for name, subset in indices.items()}
