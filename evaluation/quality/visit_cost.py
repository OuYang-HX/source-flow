"""Paired finite assertion timings on trusted snapshots and registered in-memory jobs.

The checksum detects corruption. It does not authenticate the measurements.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

from . import branch_cost
from .branch_cost import _check, _compact, _digest, _header


_PAIRS = 24
_ARMS = ("old", "new")
_FACT = "finite_assertions"
_MODES = ("cold", "repeat")

_CHILD = r"""
import json
from pathlib import Path
import sys

root = Path.cwd()
sys.path.insert(0, str(root))
from evaluation.quality import branch_cost
from evaluation.cwe import replay
import jstring

def verify():
    for module, path in ((branch_cost, "evaluation/quality/branch_cost.py"),
                         (replay, "evaluation/cwe/replay.py"),
                         (jstring, "jstring/__init__.py")):
        if Path(module.__file__).resolve() != root / path:
            raise ValueError("wrong snapshot")
    for name, module in list(sys.modules.items()):
        if name.startswith("jstring.") and module is not None:
            source = Path(module.__file__).resolve()
            if not source.is_relative_to(root / "jstring") or source.suffix != ".py":
                raise ValueError("wrong module origin")
    return replay.engine_digest()

engine = verify()
jobs = json.load(sys.stdin)
row = branch_cost._trial(jobs, "finite_assertions")
if verify() != engine:
    raise ValueError("engine changed")
print(json.dumps(dict(row, engineSha256=engine), allow_nan=False))
"""


def _schedule():
    for pair in range(_PAIRS):
        for arm in (_ARMS[::-1] if pair % 2 else _ARMS):
            yield pair, arm


def _sha(value):
    _check(type(value) is str and re.fullmatch("[0-9a-f]{64}", value), "invalid SHA")
    return value


def _metadata(jobs, engines, answers):
    data = _header(jobs, engines, _PAIRS)
    return dict(data, fact=_FACT, answersSha256=answers)


def _samples(row, size):
    _check(type(row) is dict and set(row) == {"cold", "repeat", "answersSha256",
                                             "engineSha256"}, "invalid trial")
    for mode in _MODES:
        ns = row[mode]
        _check(type(ns) is list and len(ns) == size and
               all(type(n) is int and 0 < n < 2**63 for n in ns), "bad timing")
    return _sha(row["engineSha256"]), _sha(row["answersSha256"])


def _run(root, payload):
    raw = subprocess.check_output(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD],
        cwd=root, input=payload, timeout=180)
    return json.loads(raw)


def measure(out, jobs, base, head):
    """Run each arm once per pair in its own interpreter. Never overwrite evidence."""
    roots = dict(old=Path(base).resolve(), new=Path(head).resolve())
    _check(roots["old"] != roots["new"], "need separate snapshots")
    helper = Path(branch_cost.__file__).read_bytes()
    for root in roots.values():
        _check((root / "evaluation/quality/branch_cost.py").read_bytes() == helper,
               "different trial helper")
    engines, answers, rows = {}, {}, []
    data = _metadata(jobs, engines, answers)
    payload = _compact(jobs)
    for pair, arm in _schedule():
        row = _run(roots[arm], payload)
        engine, answer = _samples(row, len(jobs))
        _check(engines.setdefault(arm, engine) == engine, "engine changed")
        _check(answers.setdefault(arm, answer) == answer and
               answer == answers["old"], "different decisions")
        rows.append(dict(row, pair=pair, arm=arm))
    data["rows"] = rows
    data["checksum"] = _digest(data)
    with Path(out).open("xb") as stream:
        stream.write(_compact(data))
    return out


def _group(rows, indices):
    result = dict(count=len(indices))
    for mode in _MODES:
        old, new = ([sum(row[mode][i] for i in indices)
                     for row in rows if row["arm"] == arm] for arm in _ARMS)
        ratios = [b / a for a, b in zip(old, new)] if indices else []
        result[mode] = dict(oldNs=old, newNs=new, medianOldNs=median(old),
                            medianNewNs=median(new), newOverOld=ratios,
                            medianNewOverOld=median(ratios) if ratios else None)
    return result


def summarize(out, jobs, expected, old_engine, new_engine, groups):
    """Validate against independent engine hashes and full decisions before grouping."""
    engines = dict(old=_sha(old_engine), new=_sha(new_engine))
    answers = {}
    header = _metadata(jobs, engines, answers)
    ids = [job["id"] for job in jobs]
    _check(type(expected) is dict and set(expected) == set(ids) and
           all(type(d) is dict and d for d in expected.values()), "wrong inventory")
    for arm in _ARMS:
        answers[arm] = _digest([[k, expected[k]] for k in ids])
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
        sample = {k: v for k, v in row.items() if k not in ("pair", "arm")}
        _check(_samples(sample, len(ids)) == (engines[arm], answers[arm]),
               "wrong engine or decision")
    _check(type(groups) is dict and "all" not in groups, "invalid groups")
    positions = {k: i for i, k in enumerate(ids)}
    results = dict(all=_group(rows, range(len(ids))))
    for name, members in groups.items():
        _check(type(name) is str and name and type(members) is list and
               all(type(k) is str and k in positions for k in members) and
               len(set(members)) == len(members), "invalid group")
        results[name] = _group(rows, [positions[k] for k in members])
    return dict(header, jobs=len(ids), rawSha256=sha256(raw).hexdigest(), groups=results)
