"""Same-process paired contract timings. Checksums detect corruption only."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from jstring import Inspector, Request

from .branch_cost import _check, _compact, _digest, _header, engine_digest
from .visit_cost import _samples, _sha
from .visit_rotations import _rotate


_PAIRS = 24
_ARMS = ("before", "after")
_FACT = "finite_assertions"
_MODES = ("cold", "repeat")


def _contracts(integers=False):
    _check(type(integers) is bool, "invalid integer mode")
    options = dict(members="declared", loops="structured")
    if integers:
        options.update(integers="java32")
    return dict(before=None, after=options)


def _metadata(jobs, engine, answers, integers=False):
    return dict(_header(jobs, _sha(engine), _PAIRS), protocol="brush-cyclic-floor-v1",
                fact=_FACT, contracts=_contracts(integers), answersSha256=answers)


def _schedule(size):
    for pair in range(_PAIRS):
        for arm in (_ARMS[::-1] if pair % 2 else _ARMS):
            yield dict(pair=pair, arm=arm, offset=pair * size // _PAIRS)


def _trial(jobs, arm, engine, integers):
    cold, repeat, decisions = [], [], []
    for job in jobs:
        name = job["file"]
        sources = {name: job["source"]}
        args = name, job["start"], job["end"], _FACT
        request = Request(*args) if arm == "before" else Request(*args, _contracts(integers)[arm])
        start = perf_counter_ns()
        view = Inspector(sources)
        first = view.decide(request)
        cold.append(perf_counter_ns() - start)
        answer = _compact(first.to_dict())
        start = perf_counter_ns()
        second = view.decide(request)
        repeat.append(perf_counter_ns() - start)
        _check(answer == _compact(second.to_dict()), "different repeat")
        decisions.append([job["id"], json.loads(answer)])
        del view, first, second
    sample = dict(cold=cold, repeat=repeat, answersSha256=_digest(decisions),
                  engineSha256=engine)
    _samples(sample, len(jobs))
    return sample, decisions


def measure(path, jobs, *, integers=False):
    """Time fresh view plus decision, then a decision on that same view."""
    engine = engine_digest()
    answers, rows = {}, []
    data = _metadata(jobs, engine, answers, integers)
    for step in _schedule(len(jobs)):
        arm, offset = step["arm"], step["offset"]
        sample, decisions = _trial(_rotate(jobs, offset), arm, engine, integers)
        digest = _digest(_rotate(decisions, -offset))
        _check(answers.setdefault(arm, digest) == digest, "different trial")
        rows.append(dict(step, **sample))
    _check(engine_digest() == engine, "engine changed")
    data["rows"] = rows
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))
    return path


def _group(rows, indices):
    """Nearest-rank P95 is the 23rd smallest of 24 group totals."""
    result = dict(count=len(indices))
    for mode in _MODES:
        before, after = ([sum(row[mode][i] for i in indices)
                          for row in rows if row["arm"] == arm] for arm in _ARMS)
        ratios = [b / a for a, b in zip(before, after)] if indices else []
        result[mode] = dict(beforeNs=before, afterNs=after,
                            medianBeforeNs=median(before), medianAfterNs=median(after),
                            p95BeforeNs=sorted(before)[22], p95AfterNs=sorted(after)[22],
                            afterOverBefore=ratios,
                            medianAfterOverBefore=median(ratios) if ratios else None)
    return result


def summarize(path, jobs, expected, engine, groups, *, integers=False):
    """Verify each rotated full decision digest against independent per-arm answers."""
    return _summarize(path, jobs, expected, groups, _metadata(jobs, engine, {}, integers))


def summarize_public(path, expected, engine, groups, *, integers=False):
    """Use the pre-registered site ordering and input digest without redistributing Java."""
    from . import branch_study
    jobs, _ = branch_study.trial.workload(branch_study.raw(), "public")
    _check(_digest(jobs) == branch_study.SITES["public"], "changed public requests")
    header = dict(version=1, pairs=_PAIRS, engineSha256=_sha(engine),
                  jobsSha256=branch_study.WORK["public"], protocol="brush-cyclic-floor-v1",
                  fact=_FACT, contracts=_contracts(integers), answersSha256={})
    return _summarize(path, jobs, expected, groups, header)


def _summarize(path, jobs, expected, groups, header):
    answers, decisions = header["answersSha256"], {}
    ids = [j["id"] for j in jobs]
    _check(type(expected) is dict and set(expected) == set(_ARMS), "wrong arms")
    for arm in _ARMS:
        values = expected[arm]
        _check(type(values) is dict and set(values) == set(ids) and
               all(type(d) is dict and d for d in values.values()), "wrong inventory")
        decisions[arm] = [[k, values[k]] for k in ids]
        answers[arm] = _digest(decisions[arm])
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and raw == _compact(data), "noncanonical evidence")
    checksum = data.pop("checksum", None)
    _check(checksum == _digest(data), "bad checksum")
    rows = data.pop("rows", None)
    _check(_compact(data) == _compact(header), "wrong metadata")
    _check(type(rows) is list and len(rows) == 2 * _PAIRS, "wrong trial count")
    for row, step in zip(rows, _schedule(len(ids))):
        _check(type(row) is dict and
               _compact({k: row.get(k) for k in step}) == _compact(step), "wrong schedule")
        offset = step["offset"]
        sample = {k: v for k, v in row.items() if k not in step}
        ordered = _digest(_rotate(decisions[step["arm"]], offset))
        _check(_samples(sample, len(ids)) == (header["engineSha256"], ordered), "wrong engine or decision")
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
