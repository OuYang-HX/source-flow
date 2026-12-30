"""Compare two trusted checkouts on in-memory classroom questions, never on target programs."""
from __future__ import annotations

import json
from pathlib import Path
from statistics import median
import subprocess
import sys

from .branch_cost import _compact, _digest, _check
from .visit_cost import _schedule, _sha, _PAIRS
from .visit_rotations import _rotate

_CHILD = r"""
import gc, json, sys
from time import perf_counter_ns
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root))
import jstring
from jstring import Inspector, Request
from jstring.review import review
from evaluation.cwe.replay import engine_digest
from evaluation.quality.branch_cost import _check, _digest

def verify():
    for name, module in list(sys.modules.items()):
        if module is not None and (name == "jstring" or name.startswith("jstring.")):
            f = Path(module.__file__).resolve()
            _check(f.is_relative_to(root / "jstring") and f.suffix == ".py", "wrong engine")
    return engine_digest()

def measure(job):
    file = job["file"]
    files = {file: job["source"]}
    if job["mode"] == "reports":
        files[file] = files[file].encode()
        loc = job["spans"]
        records = []
        for i, (a, b) in enumerate(loc):
            point = dict(text=files[file][a:b].decode(), range=dict(byteOffset=dict(start=a,end=b)))
            records.append(dict(point, file=file, ruleId=str(i), metaVariables=dict(single=dict(X=point))))
        def run():
            return review(files, files, records, before_records=records, captures="X",
                          include_values=True, facts="symbols,value")
        samples, raw = [], []
        for _ in range(3):
            t = perf_counter_ns()
            result = run()
            samples.append(perf_counter_ns() - t)
            raw.append(result)
        _check(all(result["summary"]["total"] == len(records) for result in raw), "lost record")
    else:
        items = [Request(file,a,b,job["mode"]) for a,b in job["spans"]]
        single = len(items) == 1
        samples, raw = [], []
        view = None
        for _ in range(3):
            t = perf_counter_ns()
            if view is None:
                view = Inspector(files)
            result = view.decide(items[0]) if single else view.decide_many(items)
            samples.append(perf_counter_ns()-t)
            raw.append(result)
        raw = [x.to_dict() if single else [v.to_dict() for v in x] for x in raw]
    _check(raw[0] == raw[1] == raw[2], "different rerender")
    return samples, _digest(raw[0])

sha = verify()
jobs = json.load(sys.stdin)
gc.collect()
rows, answers = [], []
for job in jobs:
    times, digest = measure(job)
    rows.append(times)
    answers.append([job["id"],digest])
_check(sha == verify(), "engine changed")
print(json.dumps(dict(engine=sha,ns=rows,answers=answers)))
"""


def jobs():
    from . import palette_probe, palette_study
    items, expected, groups = palette_probe.workload(palette_study.raw())
    work = [dict(id="sequence/" + r["id"], file=r["file"], source=r["source"], mode="sequence_state",
                 spans=[[r["start"], r["end"]]]) for r in items]
    known = {k: _digest(v["sequence_state"]) for k, v in expected.items()}
    members = {"sequence/" + key: ["sequence/" + i for i in ids] for key, ids in groups.items()}
    members["sequence"] = [job["id"] for job in work]
    extra = []
    for n in (16, 128, 512):
        prefix = 'def color():\n    return "grey"'
        text = prefix + '\n\ncolors = ('
        spans = []
        for i in range(n):
            literal = '"hue' + str(i) + '"'
            spans.append([len(text), len(text) + len(literal)])
            text += literal + ", "
        text += ")\n"
        for variant, middle in (("plain", []), ("method", [[0, len(prefix)]]), ("invalid", [[0, 3]])):
            key = variant + "/" + str(n)
            extra.append(dict(id=key, mode="value", file="paint.py", source=text,
                              spans=spans[:n//2] + middle + spans[n//2:]))
        entries = ["def mix" + str(i) + "():\n    total = 5 + 2\n    return total\n" for i in range(n)]
        places, offset = [], 0
        for entry in entries:
            start = offset + entry.rindex("total")
            places.append([start, start + 5])
            offset += len(entry)
        for variant, offsets in (("distinct", places), ("repeated", places[:n//4]*4)):
            extra.append(dict(id=variant + "/" + str(n), mode="reports", file="paper.py",
                              source="".join(entries), spans=offsets))
    for r in extra:
        members[r["id"]] = [r["id"]]
    work.extend(extra)
    return work, members, {"sequence/" + k: v for k, v in known.items()}


def measure(path, base, head):
    """Use a new interpreter per arm, with balanced order and rotated questions."""
    paths = dict(old=Path(base).resolve(), new=Path(head).resolve())
    _check(paths["old"] != paths["new"], "expected two snapshots")
    work, _, _ = jobs()
    data = dict(work=_digest(work), trials=[])
    for pair, arm in _schedule():
        offset = pair * len(work) // _PAIRS
        payload = _compact(_rotate(work, offset))
        raw = subprocess.check_output([sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD],
                                      input=payload, cwd=paths[arm], timeout=180)
        data["trials"].append(dict(json.loads(raw), pair=pair, arm=arm, offset=offset))
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))


def _summary(pairs, members, index):
    old, new = ([sum(row[i][index] for i in members) for row in pairs[k]] for k in ("old", "new"))
    return dict(oldMedianNs=median(old), newMedianNs=median(new),
                oldP95Ns=sorted(old)[22], newP95Ns=sorted(new)[22],
                ratio=median(b/a for a, b in zip(old, new, strict=True)))


def summarize(path, old, new):
    work, groups, known = jobs()
    ids = {job["id"]: i for i, job in enumerate(work)}
    _check(len(ids) == len(work) and len(ids) == 378, "changed questions")
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and _compact(data) == raw and
           data.pop("checksum", None) == _digest(data), "corrupt run")
    trials = data.pop("trials", None)
    _check(data == dict(work=_digest(work)) and type(trials) is list and
           len(trials) == 2 * _PAIRS, "unexpected trial inventory")
    engines = dict(old=_sha(old), new=_sha(new))
    pairs = {"old": [], "new": []}
    for raw_row, (pair, arm) in zip(trials, _schedule(), strict=True):
        row = raw_row.copy()
        offset = pair * len(work) // _PAIRS
        answers, values = row.pop("answers"), row.pop("ns")
        _check(_compact(row) == _compact(dict(pair=pair, arm=arm, offset=offset, engine=engines[arm])),
               "wrong schedule or engine")
        _check(type(answers) is type(values) is list and len(answers) == len(values) == len(work),
               "changed timing or result inventory")
        for entry, sample, job in zip(answers, values, _rotate(work, offset), strict=True):
            _check(type(sample) is list and len(sample) == 3 and
                   all(type(ns) is int and 0 < ns < 2**63 for ns in sample), "invalid timing")
            _check(type(entry) is list and len(entry) == 2 and entry[0] == job["id"], "changed order")
            _check(known.setdefault(entry[0], _sha(entry[1])) == entry[1], "changed answer")
        pairs[arm].append(_rotate(values, -offset))
    return dict(answers=_digest(known), work=data["work"], engines=engines, pairs=_PAIRS,
                groups={k: {label: _summary(pairs, [ids[i] for i in members], j)
                            for j, label in enumerate(("first", "repeat", "third"))}
                        for k, members in groups.items()})
