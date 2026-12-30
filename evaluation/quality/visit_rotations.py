"""Supplementary order sensitivity check for trusted snapshots and neutral jobs.

Rotations change position, not timing boundaries. Checksums do not authenticate runs.
"""
from hashlib import sha256
import json
from pathlib import Path

from . import visit_cost as visit
from .visit_cost import (_ARMS, _MODES, _PAIRS, _check, _compact, _digest,
                         _group, _samples, _schedule, _sha)


def _rotate(values, offset):
    return values[offset:] + values[:offset]


def _metadata(jobs, engines, answers):
    return dict(visit._metadata(jobs, engines, answers), protocol="cyclic-floor-v1")


def measure(out, jobs, base, head):
    """Run each arm once per pair in its own interpreter. Never overwrite evidence."""
    roots = dict(old=Path(base).resolve(), new=Path(head).resolve())
    _check(roots["old"] != roots["new"], "need separate snapshots")
    helper = Path(visit.branch_cost.__file__).read_bytes()
    for root in roots.values():
        _check((root / "evaluation/quality/branch_cost.py").read_bytes() == helper,
               "different trial helper")
    engines, answers, rows = {}, {}, []
    data = _metadata(jobs, engines, answers)
    by_offset = {}
    for pair, arm in _schedule():
        offset = pair * len(jobs) // _PAIRS
        payload = _compact(_rotate(jobs, offset))
        row = visit._run(roots[arm], payload)
        engine, answer = _samples(row, len(jobs))
        _check(engines.setdefault(arm, engine) == engine, "engine changed")
        _check(by_offset.setdefault(offset, answer) == answer, "different decisions")
        if offset == 0:
            answers[arm] = answer
        rows.append(dict(row, pair=pair, arm=arm, offset=offset))
    data["rows"] = rows
    data["checksum"] = _digest(data)
    with Path(out).open("xb") as stream:
        stream.write(_compact(data))
    return out


def summarize(out, jobs, expected, old_engine, new_engine, groups):
    """Validate against independent engine hashes and full decisions before grouping."""
    engines = dict(old=_sha(old_engine), new=_sha(new_engine))
    answers = {}
    header = _metadata(jobs, engines, answers)
    ids = [job["id"] for job in jobs]
    _check(type(expected) is dict and set(expected) == set(ids) and
           all(type(d) is dict and d for d in expected.values()), "wrong inventory")
    decisions = [[k, expected[k]] for k in ids]
    answers.update(dict.fromkeys(_ARMS, _digest(decisions)))
    raw = Path(out).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and raw == _compact(data), "noncanonical evidence")
    checksum = data.pop("checksum", None)
    _check(checksum == _digest(data), "bad checksum")
    rows = data.pop("rows", None)
    _check(_compact(data) == _compact(header), "wrong metadata")
    _check(type(rows) is list and len(rows) == 2 * _PAIRS, "wrong trial count")
    for row, (pair, arm) in zip(rows, _schedule()):
        _check(type(row) is dict and type(row.get("pair")) is int and
               row.get("pair") == pair and row.get("arm") == arm, "wrong schedule")
        offset = pair * len(ids) // _PAIRS
        _check(type(row.get("offset")) is int and row["offset"] == offset, "wrong offset")
        sample = {k: v for k, v in row.items() if k not in ("pair", "arm", "offset")}
        ordered = _digest(_rotate(decisions, offset))
        _check(_samples(sample, len(ids)) == (engines[arm], ordered),
               "wrong engine or decision")
        for mode in _MODES:
            row[mode] = _rotate(row[mode], -offset)
    _check(type(groups) is dict and "all" not in groups, "invalid groups")
    positions = {k: i for i, k in enumerate(ids)}
    results = dict(all=_group(rows, range(len(ids))))
    for name, members in groups.items():
        _check(type(name) is str and name and type(members) is list and
               all(type(k) is str and k in positions for k in members) and
               len(set(members)) == len(members), "invalid group")
        results[name] = _group(rows, [positions[k] for k in members])
    return dict(header, jobs=len(ids), rawSha256=sha256(raw).hexdigest(), groups=results)
