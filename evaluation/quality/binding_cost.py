"""Paired Java constant projections. Hashes check integrity, not authenticity."""
from contextlib import ExitStack
import gc
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter_ns
import tracemalloc

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))

from evaluation.quality.branch_cost import _check, _compact, _digest, engine_digest
from evaluation.quality.visit_cost import _sha

_PAIRS = {"ns": 12, "peakBytes": 4}
_ARMS = ("before", "after")
_PHASES = ("first", "repeat")
_FACT = "finite_assertions"


def _job(size, noise, classes=1):
    files, queries = {}, []
    canvas = "package paint; public class Canvas {\n"
    for c in range(classes):
        name = f"Ink{c}"
        source = f"package paint; public final class {name} {{\n"
        source += f"private static final int BASE = {3 + c};\n"
        source += "private static final int MIX = BASE + 2;\n"
        for i in range(size):
            source += f"public static final int TONE{i} = MIX + {i};\n"
        for i in range(noise):
            source += f"public int brush{i}(int width) {{ return width + {i}; }}\n"
        files[name + ".java"] = source + "}\n"
    for i in range(size):
        c = i % classes
        name = f"Ink{c}"
        file = name + ".java"
        pos = files[file].index(name)
        provider = dict(file=file, start=pos, end=pos + len(name))
        opts = dict(members="declared", loops="structured", integers="java32",
                    projection="constants", providers=[provider], parents=[])
        canvas += f"void draw{i}() {{ "
        start = len(canvas)
        canvas += f"assert {name}.TONE{i} == {5 + c + i + i % 2};"
        queries.append(["Canvas.java", start, len(canvas), _FACT, opts])
        canvas += " }\n"
    files["Canvas.java"] = canvas + "}\n"
    return dict(id=f"{classes}classes/{noise}methods/{size}", files=files, queries=queries)


def _jobs():
    return [_job(n, m) for m in (0, 12) for n in (1, 8, 32)] + [_job(32, 12, 12)]


def _schedule(jobs):
    for metric, count in _PAIRS.items():
        for pair in range(count):
            start = pair % len(jobs)
            for key in jobs[start:] + jobs[:start]:
                for arm in (_ARMS[::-1] if pair % 2 else _ARMS):
                    yield dict(id=key, metric=metric, pair=pair, arm=arm)


def _truth(job, answers):
    _check(type(answers) is list and len(answers) == len(job["queries"]), "missing decisions")
    for i, (query, result) in enumerate(zip(job["queries"], answers, strict=True)):
        file, start, end, fact, opts = query
        provider, = opts["providers"]
        binding = dict(role="provider", file=provider["file"], line=1,
                       byteOffset=dict(start=provider["start"], end=provider["end"]))
        answer = result["answer"]
        value = answer["facts"][fact]
        enabled = value["enabled"]
        site = dict(start=start, end=end)
        _check(result["reason"] == value["status"] == "solved" and value["complete"] is True
               and answer["file"] == file and answer["byteOffset"] == value["byteOffset"] == site
               and value["boundClasses"] == [binding] and value["inputs"] == 1
               and enabled["verdict"] == ("always-stop" if i % 2 else "always-pass")
               and enabled["failureRows"] == ([0] if i % 2 else [])
               and value["disabled"]["verdict"] == "skipped", "wrong assertion result")


def _containers(obj):
    if isinstance(obj, (dict, list)):
        yield id(obj)
        for item in obj.values() if isinstance(obj, dict) else obj:
            yield from _containers(item)


def _sample(metric, run):
    gc.collect()
    if metric == "ns":
        start = perf_counter_ns()
        output = run()
        return output, perf_counter_ns() - start
    tracemalloc.start()
    try:
        output = run()
        return output, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def _trial(job, metric):
    from jstring import Inspector, Request
    requests = [Request(*q) for q in job["queries"]]

    def first():
        view = Inspector(job["files"])
        return view, view.decide_many(requests)

    (view, cold), a = _sample(metric, first)
    initial = [r.to_dict() for r in cold]
    _truth(job, initial)
    warm, b = _sample(metric, lambda: view.decide_many(requests))
    seen = set()
    for decision in cold + warm:
        ids = set(_containers(decision.answer))
        _check(seen.isdisjoint(ids), "shared mutable output")
        seen.update(ids)
    digest = _digest(initial)
    for batch in (cold, warm):
        _check(_digest([r.to_dict() for r in batch]) == digest, "decision drift")
    return dict(first=a, repeat=b, answers=digest), initial


def _engine():
    from evaluation.cwe import replay
    root = Path.cwd().resolve()
    _check(Path(replay.__file__).resolve() == root / "evaluation/cwe/replay.py", "wrong replay")
    for key, module in list(sys.modules.items()):
        if module is not None and (key == "jstring" or key.startswith("jstring.")):
            file = Path(module.__file__).resolve()
            _check(file.is_relative_to(root / "jstring") and file.suffix == ".py", "wrong engine")
    return _sha(engine_digest())


def _child():
    _check(not tracemalloc.is_tracing(), "unexpected tracing")
    engine = _engine()
    jobs = json.loads(sys.stdin.buffer.readline())
    work = _digest(jobs)
    sys.stdout.buffer.write(_compact(dict(engine=engine, work=work)))
    sys.stdout.buffer.flush()
    by_id = {j["id"]: j for j in jobs}
    sent = set()
    for line in sys.stdin.buffer:
        meta = json.loads(line)
        key = meta["id"]
        job = by_id[key]
        sample, answers = _trial(job, meta["metric"])
        row = dict(meta, engine=engine, work=_digest(job), **sample)
        if key not in sent:
            row["output"] = answers
            sent.add(key)
        sys.stdout.buffer.write(_compact(row))
        sys.stdout.buffer.flush()
        del row, answers
    _check(engine == _engine() and _digest(jobs) == work, "inputs changed")


def _read(proc):
    line = proc.stdout.readline()
    _check(line, "worker stopped")
    data = json.loads(line)
    _check(_compact(data) == line, "bad worker output")
    return data


def _stats(values):
    a, b = values
    ratios = [y / x for x, y in zip(a, b, strict=True)]
    return dict(before=median(a), after=median(b), ratio=median(ratios), pairedRatios=ratios)


def _validate(jobs, data, engines):
    rows, outputs = data["trials"], data["outputs"]
    ids = [j["id"] for j in jobs]
    _check(set(data) == {"work", "engines", "trials", "outputs"} and data["work"] == _digest(jobs)
           and data["engines"] == engines and set(outputs) == set(ids)
           and type(rows) is list and len(rows) == len(ids) * 2 * sum(_PAIRS.values()), "bad run")
    samples = {}
    for job in jobs:
        key = job["id"]
        _truth(job, outputs[key])
        samples[key] = {m: {p: ([], []) for p in _PHASES} for m in _PAIRS}
    work = {j["id"]: _digest(j) for j in jobs}
    answers = {k: _digest(outputs[k]) for k in ids}
    for row, meta in zip(rows, _schedule(ids), strict=True):
        key, arm = meta["id"], meta["arm"]
        rest = row.copy()
        for phase in _PHASES:
            value = rest.pop(phase, None)
            _check(type(value) is int and 0 < value < 2**63, "bad measurement")
            samples[key][meta["metric"]][phase][_ARMS.index(arm)].append(value)
        expected = dict(meta, engine=engines[arm], answers=answers[key], work=work[key])
        _check(_compact(rest) == _compact(expected), "schedule, engine or answer changed")
    return {key: {m: {p: _stats(v) for p, v in phases.items()} for m, phases in group.items()}
            for key, group in samples.items()}


def measure(path, before, after):
    jobs = _jobs()
    work = _digest(jobs)
    engines, workers, outputs, trials = {}, {}, {}, []
    with ExitStack() as stack:
        for arm, root in zip(_ARMS, (before, after), strict=True):
            cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve())]
            proc = stack.enter_context(subprocess.Popen(cmd, cwd=root, stdin=subprocess.PIPE,
                                                         stdout=subprocess.PIPE))
            stack.callback(proc.kill)
            workers[arm] = proc
            proc.stdin.write(_compact(jobs))
            proc.stdin.flush()
            hello = _read(proc)
            _check(hello["work"] == work, "different workload")
            engines[arm] = _sha(hello["engine"])
        for meta in _schedule([j["id"] for j in jobs]):
            proc = workers[meta["arm"]]
            proc.stdin.write(_compact(meta))
            proc.stdin.flush()
            row = _read(proc)
            if "output" in row:
                output = row.pop("output")
                _check(_digest(outputs.setdefault(meta["id"], output)) == row["answers"]
                       == _digest(output), "different answers")
            trials.append(row)
        for proc in workers.values():
            proc.stdin.close()
            _check(proc.wait(timeout=60) == 0 and not proc.stdout.read(), "worker failed")
    data = dict(work=work, engines=engines, outputs=outputs, trials=trials)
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
    groups = _validate(_jobs(), data, engines)
    return dict(work=data["work"], engines=engines, pairs=dict(_PAIRS),
                rawSha256=sha256(raw).hexdigest(), groups=groups)


if __name__ == "__main__":
    _child()
