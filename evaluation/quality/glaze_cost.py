"""Paired, isolated measurements of repeat queries and deletion-only reports."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))

from evaluation.quality.binding_cost import (
    _ARMS, _PAIRS, _PHASES, _check, _compact, _containers, _digest, _engine,
    _read, _sample, _schedule, _sha, _stats,
)


def _projection(count):
    source = "def pick(x,y): return y\n"
    requests = []
    for i in range(count):
        source += f"def paint{i}():\n    hue = {10+i}\n    mix = pick(3,hue)\n    tone = pick(4,mix)\n    return tone\n"
        pos = source.rindex("tone")
        requests.append([pos, pos+4, source.index(f"hue = {10+i}") + 6])
    return dict(id=f"projection/{count}", kind="projection", source=source, requests=requests)


def _deletion(removed, count=512):
    lines = [f"def mix{i}():\n    return 3 + 4\n" for i in range(count)]
    return dict(id=f"deletion/{removed}", kind="deletion", before="".join(lines),
                after="".join(lines[removed:]), total=count, removed=removed)


def _axis():
    from evaluation.quality import axis_study
    cases = axis_study.study.boards()
    expected = axis_study.raw()["answers"]
    rows = []
    for case in cases:
        key = case["id"]
        observation = expected[key][1]
        rows.append({**{k: case[k] for k in ("id", "file", "source", "start", "end")},
                     "answer": _digest(observation)})
    _check(len(rows) == len(expected) == 280, "changed reference set")
    return dict(id="registered/280", kind="registered", rows=rows)


def _jobs():
    return [_axis(), *(_projection(n) for n in (1, 8, 16, 32)), *(_deletion(n) for n in (0, 1, 256, 512))]


def _records(source):
    rows, pos = [], 0
    while (pos := source.find("3 + 4", pos)) != -1:
        item = dict(text="3 + 4", range=dict(byteOffset=dict(start=pos, end=pos+5)))
        rows.append(dict(item, file="paper.py", ruleId="add", metaVariables=dict(single=dict(X=item))))
        pos += 5
    return rows


def _measure_review(job, metric):
    from jstring.review import review
    from jstring.review_context import context_pages
    before, after = ({"paper.py": job[k].encode()} for k in ("before", "after"))
    opts = dict(captures="X", facts="symbols,value", before_records=_records(job["before"]),
                after_records=_records(job["after"]))
    expected = {k: n for k, n in (("unchanged", job["total"]-job["removed"]),
                                   ("removed", job["removed"])) if n}

    def produce(pending):
        stats = {}
        report = review(before, after, stats=stats, pending_only=pending, **opts)
        return report, stats, list(context_pages(report, max_bytes=65536))

    (full, stats, a), first = _sample(metric, lambda: produce(False))
    (brief, details, b), repeat = _sample(metric, lambda: produce(True))
    _check(full["summary"]["byStatus"] == expected and not full["mappingLimited"] and
           not full["sourceErrors"], "different deletion result")
    pending = [i for i in full["items"] if i["needsReview"]]
    _check(brief == dict(full, items=pending, pendingOnly=True)
           and a == b and stats == details, "different pending output")
    output = dict(full=_digest(full), brief=_digest(brief), stats=_digest(stats),
                  pages=[sha256(p).hexdigest() for p in a])
    return dict(first=first, repeat=repeat, answers=_digest(output))


def _measure_queries(job, metric):
    from jstring import Inspector, Request
    fact = "argument_sources"
    if job["kind"] == "projection":
        groups = [({"paint.py": job["source"]},
                   [Request("paint.py", a, b, fact, {"returns": "parameters"}) for a, b, _ in job["requests"]])]
    else:
        groups = [({r["file"]: r["source"]}, [Request(r["file"], r["start"], r["end"], fact,
                                                   {"returns": "parameters"})]) for r in job["rows"]]

    def first():
        views = [Inspector(files) for files, _ in groups]
        return views, repeat(views)

    def repeat(views):
        return [decision for v, (_, queries) in zip(views, groups, strict=True)
                for decision in v.decide_many(queries)]

    (views, cold), a = _sample(metric, first)
    warm, b = _sample(metric, lambda: repeat(views))
    seen, outputs = set(), []
    for result, check in zip(cold, warm, strict=True):
        for decision in (result, check):
            ids = set(_containers(decision.answer))
            _check(seen.isdisjoint(ids), "shared answers")
            seen.update(ids)
        digest = _digest(result.to_dict())
        _check(digest == _digest(check.to_dict()), "different repeat")
        outputs.append(digest)
    if job["kind"] == "projection":
        for request, decision in zip(job["requests"], cold, strict=True):
            value = decision.answer["facts"][fact]
            route, = value["paths"]
            pos = route["terminal"]["site"]["byteOffset"]
            _check(value["complete"] and pos == dict(start=request[2], end=request[2]+2)
                   and [x["index"] for x in route["steps"] if x["kind"] == "return-argument"] == [1, 1],
                   "different projected argument")
    else:
        _check(outputs == [r["answer"] for r in job["rows"]], "reference answer changed")
    return dict(first=a, repeat=b, answers=_digest(outputs))


def _trial(job, metric):
    if job["kind"] == "deletion":
        return _measure_review(job, metric)
    return _measure_queries(job, metric)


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


def _validate(jobs, data, engines):
    rows = data["trials"]
    ids = [j["id"] for j in jobs]
    _check(set(data) == {"work", "engines", "trials"} and data["work"] == _digest(jobs)
           and data["engines"] == engines and type(rows) is list and
           len(rows) == len(ids) * 2 * sum(_PAIRS.values()), "different inventory")
    samples = {key: {m: {p: ([], []) for p in _PHASES} for m in _PAIRS} for key in ids}
    hashes = {j["id"]: _digest(j) for j in jobs}
    outputs = {}
    for row, meta in zip(rows, _schedule(ids), strict=True):
        key, arm = meta["id"], meta["arm"]
        rest = row.copy()
        for phase in _PHASES:
            n = rest.pop(phase, None)
            _check(type(n) is int and 0 < n < 2**63, "bad measurement")
            samples[key][meta["metric"]][phase][_ARMS.index(arm)].append(n)
        answers = outputs.setdefault(key, _sha(rest["answers"]))
        expected = dict(meta, engine=engines[arm], answers=answers, work=hashes[key])
        _check(_compact(rest) == _compact(expected), "schedule, engine or answer changed")
    groups = {k: {m: {p: _stats(v) for p, v in phases.items()} for m, phases in group.items()}
              for k, group in samples.items()}
    return outputs, groups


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
