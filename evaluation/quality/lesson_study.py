"""Verify the complete preregistered classroom observations, including zero-hit methods."""
from collections import Counter
from hashlib import sha256
from statistics import median
from time import perf_counter_ns

from . import branch_probe, lesson_runtime as runtime, lesson_syntax as syntax, syntax_lessons
from .replay import _check, _json
from .scaling import digest, read

ROOT = syntax_lessons.RESULT.parent
ENGINE = "3af1a27cd080c3a0c8d79b9cd3c3dfcc7d2511612c9258bf85fe9f37bb0ccefc"
POSITIONS = "4b3305b678e4862c8bec1537621c6c611253eea645f64c2da532cf58cfbfe62f"
REPLIES = "6a5a2639b40a6f25c99a275274012d533af44bf1661a90c27ad883fe0be24c46"
RESULTS = "3df5ea633f98a9e83fecc838dc0dc1f0fe88f40a829f85b4b1ca434ea3fe5bdb"
SUMMARY = "5afa32de1b4dffb78f831786cab49347f5855cbcfc78d8f394b899d35eff6d2b"
ROUNDS = 64


def packets(folder=ROOT):
    captured = branch_probe.load(folder / "positions.json.gz", POSITIONS)
    replies = branch_probe.load(folder / "replies.json.gz", REPLIES)
    return captured, replies


def verify(folder=ROOT, *, binary=None, archive=None):
    captured, replies = packets(folder)
    if binary is not None or archive is not None:
        _check(binary is not None and archive is not None, "both live inputs required")
        _check(_json(syntax.capture(binary, archive)) == _json(captured), "different classroom positions")
        for reverse in (False, True):
            _check(_json(runtime.observe(captured, archive, reverse=reverse)) == _json(replies),
                   "changed classroom responses")
    result = runtime.grade(captured, replies)
    expected = branch_probe.load(folder / "scores.json.gz", RESULTS)
    _check(_json(result.pop("cases")) == _json(expected), "changed method rows")
    _check(digest(folder / "summary.json") == SUMMARY and
           _json(result) == _json(read(folder / "summary.json")), "changed totals")
    decisions = [r for group in replies.values() for r in group or []]
    return dict(results=result, counts=dict(Counter(row["reason"] for row in decisions)),
                diagnostics=dict(Counter(t for row in decisions for t in row["diagnostics"])),
                sites=sum(len(c["hits"] or []) for c in captured["cases"]),
                families=len({(case["cwe"], case["family"]) for case in expected}),
                unmatched=sum(c["hits"] == [] for c in captured["cases"]),
                unrelated=sum(captured["cross_cwe_hits"].values()))


def measure(archive, output, folder=ROOT):
    """Time only the extra per-file work with inputs and locations already in memory."""
    from evaluation.cwe.replay import engine_digest
    _check(engine_digest() == ENGINE, "unexpected timing engine")
    captured, replies = packets(folder)
    source = syntax._inputs(archive)
    jobs = [(str(case["number"]), case, source[runtime._name(case["number"])][3])
            for case in captured["cases"]]
    rows = []
    for index in range(-1, ROUNDS):
        start = perf_counter_ns()
        results = {key: runtime._at(case, data) for key, case, data in jobs}
        ns = perf_counter_ns() - start
        _check(_json(results) == _json(replies), "different answers in timed pass")
        rows.append(dict(index=index, elapsedNs=ns, replies=sha256(_json(results)).hexdigest()))
    packet = dict(engine=ENGINE, positions=POSITIONS, rows=rows)
    report = timing(packet)
    with output.open("xb") as stream:
        stream.write(_json(packet))
    return report


def timing(packet):
    _check(packet.keys() == {"engine", "positions", "rows"} and packet["engine"] == ENGINE
           and packet["positions"] == POSITIONS, "wrong timing inputs")
    times = []
    for i, row in zip(range(-1, ROUNDS), packet["rows"], strict=True):
        ns = row["elapsedNs"]
        _check(row.keys() == {"index", "elapsedNs", "replies"} and type(ns) is int and ns > 0
               and type(row["index"]) is int and row["index"] == i and row["replies"] == REPLIES,
               "invalid sample")
        if i >= 0:
            times.append(ns)
    return dict(samples=len(times), medianNs=median(times), p95Ns=sorted(times)[60])
