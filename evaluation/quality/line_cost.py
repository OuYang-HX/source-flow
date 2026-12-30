"""Paired measurements of batch transport and bounded snippet comparisons."""
from contextlib import ExitStack, chdir
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))

from evaluation.quality import decide_examples as examples, wire_cost as batch, wire_study
from evaluation.quality.binding_cost import (
    _ARMS, _PAIRS, _check, _compact, _digest, _engine, _read, _sample, _schedule, _sha,
)
from evaluation.quality.glaze_cost import _validate
from evaluation.quality.scaling import read


def _jobs():
    controls = read(wire_study.ROOT / "timings.json")["linux-a"]["controls"]
    jobs = [dict(id=f"batch/{item['rows']}", **item) for item in controls]
    jobs.extend(dict(id=f"{kind}/{n}", span=n, kind=kind, rows=64)
                for kind, n in (("match", 3), ("stale", 256), ("stale", 131072), ("stale", 8388608)))
    return jobs


def _batch_trial(job, metric):
    files, rows = examples.examples()
    data = ("\n".join(rows) + "\n").encode() * (job["rows"] // len(rows))
    _check(len(data) == job["inputBytes"] and sha256(data).hexdigest() == job["source"], "different input")

    def run():
        out = batch._Digest()
        batch._run(["decide", *files], data, out, None)
        return out

    with TemporaryDirectory() as path, chdir(path):
        for name, text in files.items():
            Path(name).write_bytes(text)
        a, cost = _sample(metric, run)
        b, again = _sample(metric, run)
    _check(all(x.size == job["outputBytes"] and x.digest.hexdigest() == job["answers"]
               for x in (a, b)), "CLI drift")
    return dict(first=cost, repeat=again, answers=job["answers"])


def _trial(job, metric):
    from jstring.decide_cli import _request
    from jstring.decisions import Reason, Request
    if "kind" not in job:
        return _batch_trial(job, metric)
    start, end = 2, 2 + job["span"]
    name = "page.py"
    sources = {os.path.abspath(name): b"# " + "青".encode() + b" " * (job["span"]-3) + b"\n"}
    data = _compact(dict(file=name, start=start, end=end, text="青", fact="syntax"))

    def run():
        return [_request(data, sources) for _ in range(job["rows"])]

    first, a = _sample(metric, run)
    repeat, b = _sample(metric, run)
    if job["kind"] == "match":
        expected = Request(os.path.abspath(name), start, end, "syntax")
        _check(first == repeat == [expected] * job["rows"], "lost exact text")
        answer = dict(match=True)
    else:
        _check(all(r.reason == Reason.INVALID_INPUT and r.answer is None for r in first + repeat),
               "stale text accepted")
        answer = first[0].to_dict()
        _check(all(_compact(r.to_dict()) == _compact(answer) for r in first + repeat), "diagnostic drift")
    return dict(first=a, repeat=b, answers=_digest(answer))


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
