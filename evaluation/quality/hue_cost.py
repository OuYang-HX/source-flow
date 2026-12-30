"""Paired event decisions. No source text in a query is ever executed."""
from contextlib import ExitStack
from copy import deepcopy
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


def _jobs():
    files = {"paper.py": """def draw(a:bool):
    if a: prime()
    line()

def roll():
    hue=41
    mark(hue)
"""}

    def span(text):
        i = files["paper.py"].index(text)
        return dict(start=i, end=i+len(text))

    def query(text, name, args, status, reason="solved"):
        return dict(query=dict(file="paper.py", fact=name, contract=args, **span(text)),
                    reason=reason, status=status)

    point = "line()"
    anchor = span("prime()")
    mark = span("mark(hue)")
    state = dict(initial=0, phase="before", allowed=[1], events=[dict(anchor, next=[1, 1])])

    def balance(upper):
        args = dict(initial=0, phase="before", lower=0, upper=upper, events=[dict(anchor, delta=1)])
        return query(point, "event_balance", args, "all")

    base = [query(point, "event_order", dict(predecessor=anchor), "mixed"),
            query(point, "event_protocol", state, "mixed"),
            query(point, "guarded_events", state, "mixed"),
            query("if a: prime()", "guarded_events", dict(state, comparison="condition"), "mixed"),
            query("mark(hue)", "alias_events", dict(initial=0, phase="after", allowed=[1],
                  tickets=[span("41")], events=[dict(mark, next=[1, 1])]), "all"),
            balance(1)]
    mixed = base + [query(point, "event_protocol", dict(state, initial=7), "unknown", "indeterminate"),
                    query(point, "event_protocol", dict(state, initial=False), None, "invalid_input")]

    def panel(label, rows):
        return dict(id=f"{label}/{len(rows)}", files=files, rows=[deepcopy(x) for x in rows])

    distinct = [balance(i+1) for i in range(192)]
    return [panel("single", [base[2]]), panel("six", base), panel("distinct", distinct),
            panel("repeated", base * 32), panel("overflow", distinct[:48] * 4),
            panel("mixed", mixed * 24)]


def _trial(job, metric):
    from jstring import Inspector, Request
    batch = [Request(**r["query"]) for r in job["rows"]]

    def first():
        view = Inspector(job["files"])
        return view, view.decide_many(batch)

    (view, left), first_cost = _sample(metric, first)
    right, repeat_cost = _sample(metric, lambda: view.decide_many(batch))
    seen, outputs = set(), []
    for a, b, expected in zip(left, right, job["rows"], strict=True):
        for item in (a, b):
            ids = set(_containers(item.answer))
            _check(seen.isdisjoint(ids), "shared nested output")
            seen.update(ids)
        current = a.to_dict()
        _check(_compact(current) == _compact(b.to_dict()), "different repeat")
        _check(current["reason"] == expected["reason"], "wrong decision")
        value = current["answer"]
        status = value["facts"][expected["query"]["fact"]]["status"] if value is not None else None
        _check(status == expected["status"], "wrong event status")
        outputs.append(current)
    return dict(first=first_cost, repeat=repeat_cost, answers=_digest(outputs))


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
