"""Isolated comparisons of complete and pending-only report publication."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))

from evaluation.bench_incremental import fixture
from evaluation.quality.binding_cost import (
    _ARMS, _PAIRS, _check, _compact, _digest, _engine, _read, _sample, _schedule, _sha,
)
from evaluation.quality.glaze_cost import _validate


def _layout(label, facts=None, n=100, mode="units"):
    left, right = fixture(n, "state")
    return dict(id=label, file="layout.py", mode=mode, count=n, facts=facts,
                before=left["layout.py"].decode(), after=right["layout.py"].decode())


def _chain(ext, n=24, steps=16):
    def source(edited):
        parts = ["class Paper {"] if ext == "java" else []
        for i in range(n):
            parts.append(f"int width{i}(int x) {{" if ext == "java" else f"def width{i}(x):")
            previous = "x"
            for j in range(steps):
                k = 2 if edited and i == n//2 and j == 0 else 1
                statement = f"step{j} = {previous} + {k}"
                parts.append("    int " + statement + ";" if ext == "java" else "    " + statement)
                previous = f"step{j}"
            parts.append("    return " + previous + ("; }" if ext == "java" else ""))
        if ext == "java":
            parts.append("}")
        return "\n".join(parts)+"\n"

    return dict(id=f"chain/{ext}", mode="units", count=n, file="Paper."+ext, facts=None,
                before=source(False), after=source(True))


def _jobs():
    return [_layout("default"), _layout("state", "state"), _layout("all", "all", 24),
            _layout("ir", "ir,reaching"), _layout("points", "control", 40, "points"),
            _layout("roles", "control", 40, "roles"),
            _chain("py"), _chain("java")]


def _records(file, src, roles=False):
    rows = []
    for m in re.finditer(r"\bsize\b", src):
        span = dict(range=dict(byteOffset=dict(start=m.start(), end=m.end())), text=m[0])
        label = "draw"
        if roles:
            tail = src[m.end():].lstrip(" ")
            label = "definition" if tail.startswith("=") else "read"
        rows.append(dict(span, file=file, ruleId=label, metaVariables={"single": {"X": span}}))
    return rows


def _trial(job, metric):
    from jstring.review import review
    from jstring.inspection import STRUCTURAL
    file = job["file"]
    left, right = ({file: job[side].encode()} for side in ("before", "after"))
    flags = {} if job["facts"] is None else dict(facts=job["facts"])
    points = job["mode"] != "units"
    roles = job["mode"] == "roles"
    if points:
        flags.update(before_records=_records(file, job["before"], roles),
                     after_records=_records(file, job["after"], roles),
                     captures="X")

    def render(pending):
        stats = {}
        report = review(left, right, stats=stats, pending_only=pending, **flags)
        return report, stats

    (full, counts), a = _sample(metric, lambda: render(False))
    (brief, again), b = _sample(metric, lambda: render(True))
    ambiguous = points and not roles
    expected = job["count"] * (2 if points else 1) + (2 if ambiguous else 0)
    _check(len(full["items"]) == expected and full["summary"]["total"] == expected
           and not full["sourceErrors"] and not full["mappingLimited"], "missing units")
    if job["facts"] is None:
        _check(full["analyses"] == list(STRUCTURAL), "wrong default")
    pending = [i for i in full["items"] if i["needsReview"]]
    # Two captures with a common rule cannot be paired inside the edited
    # scope. Retain the two unmatched sites from each revision.
    if points:
        statuses = dict(unchanged=2 * (job["count"]-1))
        statuses.update({"unpaired": 4} if ambiguous else {"changed": 2})
        _check(full["summary"]["byStatus"] == statuses, "different pairing")
    _check(len(pending) == (4 if ambiguous else 2 if points else 1) and counts == again and
           brief == dict(full, items=pending, pendingOnly=True), "different suppression")
    return dict(first=a, repeat=b, answers=_digest([full, brief, counts]))


def _child():
    engine = _engine()
    jobs = _jobs()
    work = _digest(jobs)
    by_id = {job["id"]: job for job in jobs}
    sys.stdout.buffer.write(_compact(dict(engine=engine, work=work)))
    sys.stdout.buffer.flush()
    for line in sys.stdin.buffer:
        meta = json.loads(line)
        job = by_id[meta["id"]]
        sample = _trial(job, meta["metric"])
        row = dict(meta, engine=engine, work=_digest(job), **sample)
        sys.stdout.buffer.write(_compact(row))
        sys.stdout.buffer.flush()
    _check(engine == _engine() and _digest(jobs) == work, "changed jobs or engine")


def measure(path, before, after):
    jobs = _jobs()
    work = _digest(jobs)
    engines, workers, trials = {}, {}, []
    with ExitStack() as stack:
        for arm, root in zip(_ARMS, (before, after), strict=True):
            cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve())]
            proc = stack.enter_context(subprocess.Popen(cmd, cwd=root, stdin=subprocess.PIPE,
                                                         stdout=subprocess.PIPE))
            stack.callback(proc.kill)
            workers[arm] = proc
            hello = _read(proc)
            _check(hello["work"] == work, "different workload")
            engines[arm] = _sha(hello["engine"])
        for meta in _schedule([j["id"] for j in jobs]):
            proc = workers[meta["arm"]]
            proc.stdin.write(_compact(meta))
            proc.stdin.flush()
            trials.append(_read(proc))
        for proc in workers.values():
            proc.stdin.close()
            _check(proc.wait(timeout=60) == 0 and not proc.stdout.read(), "worker failed")
    data = dict(work=work, engines=engines, trials=trials)
    _validate(jobs, data, engines)
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))
    return path


def summarize(path, before_sha, after_sha):
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and _compact(data) == raw and
           data.pop("checksum", None) == _digest(data), "corrupt run")
    engines = dict(before=_sha(before_sha), after=_sha(after_sha))
    outputs, groups = _validate(_jobs(), data, engines)
    return dict(work=data["work"], engines=engines, pairs=dict(_PAIRS), outputs=outputs,
                rawSha256=sha256(raw).hexdigest(), groups=groups)


if __name__ == "__main__":
    _child()
