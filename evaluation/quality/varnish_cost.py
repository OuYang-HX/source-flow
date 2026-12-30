"""Paired component queries. No source text in a query is ever executed."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))

from evaluation.quality.binding_cost import (
    _ARMS, _PAIRS, _check, _compact, _containers, _digest, _engine,
    _read, _sample, _schedule, _sha,
)
from evaluation.quality.glaze_cost import _validate


_LOCAL = {"boundary": "function"}
_SNAPSHOT = "a4aa9e9b942ecc31fdc615498837ce81eb92c62ee3dad7cc234c30b9fdde1445"


def _registered():
    from evaluation.quality import branch_probe, ochre_probe
    answers = branch_probe.load(ochre_probe.ROOT / "answers.json.gz", _SNAPSHOT)["answers"]
    groups = []
    for row in ochre_probe.boards():
        ref = answers[row["id"]][1]
        groups.append(dict(files={row["file"]: row["source"]}, label=row["id"],
                           rows=[dict(file=row["file"], start=row["start"], end=row["end"],
                                      options=dict(_LOCAL), digest=_digest(ref), status=ref["reason"])]))
    _check(len(groups) == len(answers) == 448, "different registered inputs")
    return dict(id="registered/448", views=groups)


def _single(label, text, offsets, options, status="solved"):
    queries = [dict(file="paint.py", start=a, end=b, options=dict(options), status=status) for a, b in offsets]
    return dict(id=f"{label}/{len(queries)}", views=[dict(label="drawing", files={"paint.py": text}, rows=queries)])


def _local(n, repeated=False):
    src = "def label(tag):\n    base='green'\n"
    spans = []
    for i in range(n if not repeated else 1):
        src += f"    layer{i} = base + tag\n"
        pos = src.rindex("base")
        spans.append([pos, pos+4])
    src += "    return layer0\n"
    return _single("repeated" if repeated else "local", src, spans * (n if repeated else 1), _LOCAL)


def _helpers(count):
    src = "def sum_pair(a, b): return a + b\n"
    spans = []
    for i in range(count):
        src += f"def mark{i}(n):\n    tone=sum_pair(n,7)\n    return tone\n"
        pos = src.rindex("tone")
        spans.append([pos, pos+4])
    return _single("helpers", src, spans, dict(_LOCAL, returns="expressions"))


def _jobs():
    src = ("def word(flag):\n    x='e' if flag else 'en'\n    y='nd' if flag else 'd'\n"
           "    tone=x+y\n    return tone\n")
    pos = src.rindex("tone")
    spans = [(pos, pos+4)] * 32
    return [_registered(), _local(1), _local(64), _local(64, True), _helpers(32),
            _single("choices", src, spans, dict(_LOCAL, choices="boolean-text")),
            _single("unsupported", src.replace("x+y", "f()"), spans, _LOCAL, "unsupported")]


def _trial(job, metric):
    from jstring import Inspector, Request
    groups = [(case["files"], [Request(r["file"], r["start"], r["end"], "argument_sources", r["options"])
                                for r in case["rows"]]) for case in job["views"]]

    def repeat(views):
        return [v.decide_many(queries) for v, (_, queries) in zip(views, groups, strict=True)]

    def first():
        views = [Inspector(files) for files, _ in groups]
        return views, repeat(views)

    (views, cold), first_cost = _sample(metric, first)
    warm, repeat_cost = _sample(metric, lambda: repeat(views))
    seen, outputs = set(), []
    for spec, initial, repeated in zip(job["views"], cold, warm, strict=True):
        for a, b, row in zip(initial, repeated, spec["rows"], strict=True):
            for reply in (a, b):
                ids = list(_containers(reply.answer))
                _check(len(ids) == len(set(ids)) and seen.isdisjoint(ids), "shared result container")
                seen.update(ids)
            value = a.to_dict()
            _check(_compact(value) == _compact(b.to_dict()) and value["reason"] == row["status"],
                   "changed answer or refusal")
            checksum = _digest(value)
            if "digest" in row:
                _check(row["digest"] == checksum, "changed registered answer")
            outputs.append(checksum)
    return dict(first=first_cost, repeat=repeat_cost, answers=_digest(outputs))


def _shared():
    # Only compare requests already supported by the frozen pre-batch engine.
    return [job for job in _jobs() if all(r["options"] == _LOCAL
            for v in job["views"] for r in v["rows"])]


def _child():
    engine = _engine()
    jobs = _shared()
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
    jobs = _shared()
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
    outputs, groups = _validate(_shared(), data, engines)
    return dict(work=data["work"], engines=engines, pairs=dict(_PAIRS), outputs=outputs,
                rawSha256=sha256(raw).hexdigest(), groups=groups)


if __name__ == "__main__":
    _child()
