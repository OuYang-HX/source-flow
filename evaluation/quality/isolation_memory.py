"""Python allocation peaks and live bytes for three classroom report calls.

Only trusted source checkouts are supported. Checksums detect corruption, not forgery.
Drop releases each measured result immediately and checks its summary count.
Only a fourth, untraced drop call gets a full digest. Hold checks all three
digests after tracing stops. Neither mode forces garbage collection.
Live bytes include caches, tracing harness allocations and uncollected objects.
"""
from __future__ import annotations

import json
from pathlib import Path
from statistics import median
import subprocess
import sys

from .branch_cost import _check, _compact, _digest
from .visit_cost import _sha

_IDS = ("distinct/512", "repeated/512")
_MODES = ("drop", "hold")
_PAIRS = 4

_CHILD = r"""
import json, sys, tracemalloc
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root))
import jstring
from jstring.review import review
from evaluation.cwe import replay
from evaluation.quality import branch_cost
from evaluation.quality.branch_cost import _check, _digest

def verify():
    for module, path in ((branch_cost, "evaluation/quality/branch_cost.py"),
                         (replay, "evaluation/cwe/replay.py"),
                         (jstring, "jstring/__init__.py")):
        _check(Path(module.__file__).resolve() == root / path, "wrong checkout")
    for name, module in list(sys.modules.items()):
        if name.startswith("jstring.") and module is not None:
            source = Path(module.__file__).resolve()
            _check(source.is_relative_to(root / "jstring") and source.suffix == ".py",
                   "wrong engine")
    return replay.engine_digest()

engine = verify()
job, mode = json.load(sys.stdin)
file = job["file"]
files = {file: job["source"].encode()}
records = []
for i, (a, b) in enumerate(job["spans"]):
    point = dict(text=files[file][a:b].decode(), range=dict(byteOffset=dict(start=a,end=b)))
    records.append(dict(point, file=file, ruleId=str(i), metaVariables=dict(single=dict(X=point))))

def run():
    result = review(files, files, records, before_records=records, captures="X",
                    include_values=True, facts="symbols,value")
    _check(type(result) is dict and type(result.get("summary")) is dict, "bad report")
    count = result["summary"].get("total")
    _check(type(count) is int and count == len(records), "lost record")
    counts.append(count)
    return result

counts = []
held = [None] * 3
live = [None] * 3
peaks = [None] * 3
_check(not tracemalloc.is_tracing(), "tracing already active")
tracemalloc.start()
for i in range(3):
    if mode == "hold":
        held[i] = run()
    else:
        run()
    live[i], peaks[i] = tracemalloc.get_traced_memory()
tracemalloc.stop()
answers = [_digest(value) for value in held] if mode == "hold" else [_digest(run())]
_check(verify() == engine, "engine changed")
print(json.dumps(dict(engine=engine, counts=counts, answers=answers, work=_digest(job), mode=mode,
                      liveBytes=live, cumulativePeakBytes=peaks)))
"""


def _jobs():
    from .isolation_cost import jobs
    work = [job for job in jobs()[0] if job["id"] in _IDS]
    _check(tuple(job["id"] for job in work) == _IDS and
           all(job["mode"] == "reports" and job["file"] == "paper.py" and
               len(job["spans"]) == 512 for job in work), "changed classroom jobs")
    return work


def _schedule(work):
    for job in work:
        for mode in _MODES:
            for pair in range(_PAIRS):
                for arm in (("new", "old") if pair % 2 else ("old", "new")):
                    yield job, mode, pair, arm


def _validate(row, job, mode, pair, arm, engines, expected):
    _check(type(row) is dict, "missing sample")
    meta = row.copy()
    live = meta.pop("liveBytes", None)
    peaks = meta.pop("cumulativePeakBytes", None)
    _check(type(live) is type(peaks) is list and len(live) == len(peaks) == 3 and
           all(type(n) is int and 0 <= n < 2**63 for n in live + peaks) and
           peaks == sorted(peaks) and all(0 < p and n <= p for n, p in zip(live, peaks)),
           "invalid memory samples")
    key = job["id"]
    answers = meta.get("answers")
    _check(type(answers) is list and answers, "missing answer")
    engine = engines.setdefault(arm, _sha(meta.get("engine")))
    answer = expected.setdefault(key, _sha(answers[0]))
    wanted = dict(id=key, mode=mode, pair=pair, arm=arm, engine=engine,
                  work=_digest(job), counts=[512] * (3 if mode == "hold" else 4),
                  answers=[answer] * (3 if mode == "hold" else 1))
    _check(_compact(meta) == _compact(wanted), "wrong schedule, workload, engine or answer")


def measure(path, base, head):
    """Use a fresh isolated interpreter for each arm of each job and mode."""
    roots = dict(old=Path(base).resolve(), new=Path(head).resolve())
    _check(roots["old"] != roots["new"], "need separate snapshots")
    work = _jobs()
    rows, engines, answers = [], {}, {}
    for job, mode, pair, arm in _schedule(work):
        raw = subprocess.check_output(
            [sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD],
            cwd=roots[arm], input=_compact([job, mode]), timeout=180)
        row = dict(json.loads(raw), id=job["id"], pair=pair, arm=arm)
        _validate(row, job, mode, pair, arm, engines, answers)
        rows.append(row)
    data = dict(version=1, work=_digest(work), rows=rows)
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))


def summarize(path, old_digest, new_digest, expected):
    """Drop validates a fourth untraced call. Hold validates all three measured calls.

    Report median triplet peak and median live bytes after calls 1, 2 and 3.
    """
    work = _jobs()
    engines = dict(old=_sha(old_digest), new=_sha(new_digest))
    _check(type(expected) is dict and set(expected) == set(_IDS), "wrong answer inventory")
    answers = {key: _sha(value) for key, value in expected.items()}
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and _compact(data) == raw and
           data.pop("checksum", None) == _digest(data), "corrupt run")
    rows = data.pop("rows", None)
    schedule = list(_schedule(work))
    _check(_compact(data) == _compact(dict(version=1, work=_digest(work))) and
           type(rows) is list and len(rows) == len(schedule), "wrong inventory")
    groups = {}
    for row, (job, mode, pair, arm) in zip(rows, schedule, strict=True):
        _validate(row, job, mode, pair, arm, engines, answers)
        groups.setdefault(job["id"], {}).setdefault(mode, {}).setdefault(arm, []).append(row)
    for modes in groups.values():
        for arms in modes.values():
            for arm, samples in arms.items():
                arms[arm] = dict(medianPeakBytes=median(s["cumulativePeakBytes"][-1] for s in samples),
                                 medianLiveBytes=[median(s["liveBytes"][i] for s in samples)
                                                  for i in range(3)])
    return dict(data, pairs=_PAIRS, engines=engines, answers=answers, groups=groups)
