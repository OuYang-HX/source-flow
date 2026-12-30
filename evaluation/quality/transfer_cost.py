"""Source-only drawing workload. The caller supplies the public decision API."""
import hashlib
import json
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median
from time import perf_counter_ns

FILE = "sketch.py"
FACT = "input_transfer"
PHASES = ("build", "first", "repeat", "move")
CASES = tuple(product((1, 3, 6, 7), (1, 2, 3), (0, 48)))
WARM = 2
RUNS = 16


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _drawing(depth, copies, extras):
    source = "def dot(ink):\n    return ink\n\n"
    target = "dot"
    levels = []
    for level in range(1, depth + 1):
        name = "draw" if level == depth else f"stroke{level}"
        params = "color, pen" if level == depth else "shade"
        arg = "color" if level == depth else "shade"
        source += f"def {name}({params}):\n"
        calls = []
        for i in range(copies):
            source += "    return " if i == copies - 1 else "    "
            start = len(source)
            source += f"{target}({arg})"
            calls.append((start, len(source)))
            source += "\n"
        levels.append(calls)
        target = name
        source += "\n"
    for i in range(extras):
        source += f"def margin{i}(width):\n    return width + {i}\n\n"
    spans = {}
    for key in ("ink", "color", "pen"):
        start = source.index(key)
        spans[key] = [start, start + len(key)]
    return source, spans, levels


def _position(site):
    if Path(site["file"]).resolve() != Path(FILE).resolve():
        raise ValueError("foreign position")
    offset = site["byteOffset"]
    return [offset["start"], offset["end"]]


def _evidence(decision):
    fact = decision.answer["facts"][FACT]
    routes = [[route["relation"], _position(route["origin"]),
               [_position(call) for call in route["calls"]]]
              for route in fact["routes"]]
    return dict(reason=decision.reason.value, status=fact["status"],
                complete=fact["complete"], comparison=fact["comparison"],
                reasons=fact["reasons"], routes=routes)


def _trial(Inspector, Request, source, spans):
    def ask(key):
        start, end = spans[key]
        return Request(FILE, *spans["ink"], FACT,
                       dict(entry=dict(file=FILE, start=start, end=end)))

    first, move = ask("color"), ask("pen")
    files = {FILE: source}
    times = [perf_counter_ns()]
    view = Inspector(files)
    times.append(perf_counter_ns())
    a = view.decide(first)
    times.append(perf_counter_ns())
    b = view.decide(first)
    times.append(perf_counter_ns())
    c = view.decide(move)
    times.append(perf_counter_ns())
    return times, [_evidence(answer) for answer in (a, b, c)]


def _header(case, index, source, spans):
    return dict(protocol="drawing-39-v1", case=list(case), trial=index,
                warmup=index < WARM, file=FILE, spans=spans, source_sha256=_digest(source))


def collect(Inspector, Request, path):
    """Write a new JSONL file. Unexpected exceptions propagate."""
    with Path(path).open("x", encoding="utf8") as stream:
        for case in CASES:
            source, spans, _ = _drawing(*case)
            for index in range(WARM + RUNS):
                times, results = _trial(Inspector, Request, source, spans)
                row = dict(**_header(case, index, source, spans), ticks_ns=times, results=results)
                print(_encode(dict(row, sha256=_digest(_encode(row)))), file=stream, flush=True)


def _check(ok, detail):
    if not ok:
        raise ValueError(detail)


def _validate(result, spans, levels, moved):
    status = result["status"]
    reasons = result["reasons"]
    _check(status in ("solved", "unsupported", "exhausted")
           and result["reason"] == status, "decision status")
    _check(isinstance(reasons, list) and all(type(x) is str for x in reasons), "reasons")
    if status == "solved":
        relation = "other" if moved else "entry"
        comparison = "no-copy" if moved else "all-copies"
        routes = [[relation, spans["color"], list(path)] for path in product(*levels)]
        _check(sorted(map(_encode, routes)) == sorted(map(_encode, result["routes"])),
               "route positions or multiplicity")
        _check(not reasons, "solved with reasons")
    else:
        comparison = "unknown"
        _check(reasons and result["routes"] == [], "incomplete route disclosure")
    _check(result["complete"] is (status == "solved")
           and result["comparison"] == comparison, "comparison")
    return status


def _stats(samples):
    return dict(n=len(samples), median_ns=median(samples), max_ns=max(samples))


def summarize(path):
    """Rebuild expected schedules and route positions without importing an engine."""
    groups = []
    previous = -1
    with Path(path).open(encoding="utf8") as stream:
        for case in CASES:
            source, spans, levels = _drawing(*case)
            samples = {}
            counts = Counter()
            causes = Counter()
            for index in range(WARM + RUNS):
                line = stream.readline()
                _check(line, "missing trial")
                row = json.loads(line)
                _check(line == _encode(row) + "\n", "noncanonical row")
                digest = row.pop("sha256")
                _check(_digest(_encode(row)) == digest, "row digest")
                ticks = row.pop("ticks_ns")
                results = row.pop("results")
                _check(_encode(row) == _encode(_header(case, index, source, spans)), "schedule")
                _check(len(ticks) == 5 and all(type(t) is int for t in ticks)
                       and previous <= ticks[0] and all(a < b for a, b in zip(ticks, ticks[1:])),
                       "clock order")
                previous = ticks[-1]
                _check(len(results) == 3, "query count")
                for phase, result in zip(PHASES[1:], results):
                    status = _validate(result, spans, levels, phase == "move")
                    counts[("warm" if index < WARM else "measured") + "/" + phase + "/" + status] += 1
                    for reason in result["reasons"]:
                        causes[status + "/" + reason] += 1
                if index >= WARM:
                    for phase, start, stop in zip(PHASES, ticks, ticks[1:]):
                        key = phase if phase == "build" else phase + "/" + results[PHASES.index(phase)-1]["status"]
                        samples.setdefault(key, []).append(stop - start)
            groups.append(dict(case=list(case), counts=dict(counts), causes=dict(causes),
                               costs={key: _stats(values) for key, values in samples.items()}))
        _check(not stream.read(1), "extra trial")
    return dict(groups=groups, warmups=WARM, runs=RUNS)
