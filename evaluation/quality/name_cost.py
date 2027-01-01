"""Bounded Java caller lookup study. Only session imports the engine."""
from copy import deepcopy
import gc
import gzip
from hashlib import sha256
import json
from pathlib import Path
import platform
from random import Random
from statistics import median
from time import perf_counter_ns
import tracemalloc

_SIZES = {"small": 40, "medium": 2500, "large": 15000}
_SEED = 76031
_ARMS = ("default", "by-name")
_PAIRS = 6
_FILE = "Drawing.java"
_SOURCE = """final class Drawing {
  static int mark(int shade) { return shade; }
  static int draw(int x) { return mark(x); }
  static int preview() { return draw(3); }
}
"""
_START = _SOURCE.index("mark(x)") + len("mark(")
_MODEL = dict(selection="argument", boundary="snapshot", returns="expressions", resolution="direct-names")


def _files(count):
    files = {_FILE: _SOURCE}
    rng = Random(_SEED)
    for base in range(0, count, 100):
        name = f"Tile{base}"
        calls = "".join(f"    pixel({i} + 1, {rng.randrange(32)} + 2, 8);\n"
                        for i in range(min(100, count - base)))
        files[name + ".java"] = (
            f"final class {name} {{\n"
            "  static int pixel(int x, int y, int shade) { return x + y + shade; }\n"
            "  static void sketch() {\n" + calls + "  }\n}\n")
    return files


def _manifest(files):
    return dict(seed=_SEED, files=len(files), model=_MODEL, start=_START, end=_START+1,
                sha256=sha256(json.dumps(files, sort_keys=True).encode()).hexdigest())


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _sample(files, arm, memory):
    from jstring import Inspector, Request

    model = dict(_MODEL)
    if arm == "by-name":
        model["callerIndex"] = arm
    request = Request(_FILE, _START, _START+1, "argument_sources", model)
    gc.collect()
    if memory:
        tracemalloc.start()
    try:
        start = perf_counter_ns()
        view = Inspector(files, java_index="declarations")
        parsed = perf_counter_ns()
        first = view.decide(request)
        queried = perf_counter_ns()
        repeat = view.decide(request)
        end = perf_counter_ns()
        metrics = (dict(peak_bytes=tracemalloc.get_traced_memory()[1]) if memory else
                   dict(view_ns=parsed-start, first_ns=queried-parsed, repeat_ns=end-queried))
    finally:
        if memory:
            tracemalloc.stop()
    counts = [view.evaluator.root_of(file).descendant_count for file in files]
    return dict(arm=arm, metrics=metrics, nodes=sum(counts), largest=max(counts),
                first=first.to_dict(), repeat=repeat.to_dict())


def _site(offset, length=1):
    return dict(file=_FILE, line=_SOURCE.count("\n", 0, offset)+1,
                byteOffset=dict(start=offset, end=offset+length))


def _evidence(raw, arm, size):
    decision = deepcopy(raw)
    expected = "exhausted" if size == "large" and arm == "default" else "solved"
    _require(decision["reason"] == expected, f"{arm} expected {expected}")
    answer = decision["answer"]
    _require(all(answer[k] == v for k, v in _site(_START).items()), "wrong selection")
    graph = answer["facts"]["argument_sources"]
    _require(graph["status"] == expected and graph["indexUsed"] is True, "missing index evidence")
    if expected == "exhausted":
        _require(not graph["complete"] and not graph["nodes"] and
                 graph["reasons"] == ["caller syntax node limit exceeded"], "unexpected exhaustion")
        return decision
    _require(graph["complete"] and graph["comparison"] == "literal-only" and
             graph["invocations"] == 1 and graph["openParameters"] == 0 and
             graph["resolution"] == "direct-names" and graph["selection"] == "argument",
             "unexpected argument sources")
    nodes = graph["nodes"]
    _require(nodes[graph["root"]]["site"] == _site(_START), "wrong argument")
    incoming = [n for n in nodes if n["kind"] == "incoming-parameter"]
    literal = [n for n in nodes if n["kind"] == "literal"]
    _require(len(incoming) == len(literal) == 1 and
             incoming[0]["site"] == _site(_SOURCE.index("int x") + 4) and
             literal[0]["site"] == _site(_SOURCE.index("3")) and literal[0]["literalKind"] == "integer" and
             incoming[0]["edges"] == [dict(to=literal[0]["id"], invocation=0,
                                          call=_site(_SOURCE.index("draw(3)"), 7))], "wrong caller")
    if arm == "by-name":
        search = dict(sites=_SIZES[size]+2, candidates=1, names=1)
        _require(graph.pop("callerIndex") == arm and graph.pop("callerSearch") == search and
                 graph.pop("unresolvedSites") is None, "missing by-name evidence")
    else:
        _require(graph.pop("unresolvedSites") == 0, "unexpected unresolved calls")
    return decision


def _order(i):
    return _ARMS if i % 2 == 0 else _ARMS[::-1]


def _check(pair, i, size, reference):
    large = size == "large"
    _require([r["arm"] for r in pair] == list(_order(i)), "wrong pair order")
    comparable = []
    for row in pair:
        arm = row["arm"]
        _require(0 < row["largest"] <= min(row["nodes"], 200_000) and row["nodes"] <= 2_000_000
                 and (row["nodes"] > 200_000) == large, "unexpected syntax size")
        metrics = row["metrics"]
        keys = {"peak_bytes"} if i == _PAIRS else {"view_ns", "first_ns", "repeat_ns"}
        _require(metrics.keys() == keys and all(type(v) is int and v >= 0 for v in metrics.values()),
                 "invalid metrics")
        _require(row["first"] == row["repeat"], "repeat changed evidence")
        comparable.append(_evidence(row["first"], arm, size))
        stable = row["nodes"], row["largest"], row["first"]
        _require(stable == reference.setdefault(arm, stable), "run changed evidence")
    _require(pair[0]["nodes"] == pair[1]["nodes"] and pair[0]["largest"] == pair[1]["largest"],
             "different syntax sizes")
    _require(large or comparable[0] == comparable[1], "different decisions")


def session(output: Path) -> dict:
    _require(not tracemalloc.is_tracing(), "run without external allocation tracing")
    output.mkdir(parents=True)
    for size, count in _SIZES.items():
        files = _files(count)
        reference = {}
        data = dict(inputs=_manifest(files), system=platform.system(), python=platform.python_version(), pairs=[])
        for i in range(_PAIRS+1):
            pair = [_sample(files, arm, i == _PAIRS) for arm in _order(i)]
            data["pairs"].append(pair)
            # Preserve the first pair and any failing evidence before grading.
            with gzip.open(output / f"{size}.json.gz", "wt", encoding="utf-8") as stream:
                json.dump(data, stream)
            _check(pair, i, size, reference)
    return summary(output)


def summary(output: Path) -> dict:
    report = {}
    for size, count in _SIZES.items():
        with gzip.open(output / f"{size}.json.gz", "rt", encoding="utf-8") as stream:
            data = json.load(stream)
        pairs = data["pairs"]
        _require(data["inputs"] == _manifest(_files(count)) and len(pairs) == _PAIRS+1,
                 "different inputs or incomplete session")
        reference = {}
        for i, pair in enumerate(pairs):
            _check(pair, i, size, reference)
        result = dict(system=data["system"], python=data["python"], pairs=_PAIRS, calls=count+2,
                      nodes=pairs[0][0]["nodes"], largest=pairs[0][0]["largest"])
        for arm in _ARMS:
            rows = [r for pair in pairs for r in pair if r["arm"] == arm]
            times = {k: median(r["metrics"][k] for r in rows[:-1]) for k in rows[0]["metrics"]}
            result[arm] = dict(reason=rows[0]["first"]["reason"], median_ns=times,
                               peak_bytes=rows[-1]["metrics"]["peak_bytes"])
        report[size] = result
    return report
