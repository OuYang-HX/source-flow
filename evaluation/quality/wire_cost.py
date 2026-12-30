"""Measure the CLI adapter on selected classroom records in a warm interpreter.

The managed source snapshot is new for every sample. No sample is executed.
Use this as a single-threaded benchmark because the CLI owns stdin and stdout.
"""
from __future__ import annotations

from contextlib import chdir
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import tracemalloc
from unittest.mock import patch

from jstring.cli import main
from evaluation.cwe.replay import engine_digest
from . import decide_examples as examples

COPIES = (1, 32)
SAMPLES = {"ns": 12, "peakBytes": 4}
GROUPS = tuple((copies, window) for copies in COPIES for window in examples.WINDOWS)


class _Digest:
    """Hash output without retaining a growing buffer inside the measurement."""
    def __init__(self):
        self.digest = sha256()
        self.size = 0

    def write(self, data):
        self.size += len(data)
        self.digest.update(data)
        return len(data)


def _run(args, source, output, metric):
    with patch.object(sys, "stdin", BytesIO(source)), patch.object(sys, "stdout", output):
        if metric == "peakBytes":
            if tracemalloc.is_tracing():
                raise RuntimeError("benchmark needs its own tracing session")
            tracemalloc.start()
        try:
            start = perf_counter_ns()
            result = main(args)
            cost = perf_counter_ns() - start
            if metric == "peakBytes":
                cost = tracemalloc.get_traced_memory()[1]
        finally:
            if metric == "peakBytes":
                tracemalloc.stop()
    if result:
        raise ValueError("nonzero CLI exit")
    return cost


def _control(files, rows, expected, transport, copies):
    source = ("\n".join(rows) + "\n").encode() * copies
    output = BytesIO()
    _run(["decide", *files, "--window", "1"], source, output, None)
    reference, bad = [], set()
    for i in range(copies):
        offset = i * len(rows)
        reference.extend(dict(row, line=row["line"] + offset) for row in expected)
        bad.update(n + offset for n in transport)
    wire = output.getvalue()
    examples.compare(wire.decode(), reference, bad)
    return source, dict(rows=len(reference), inputBytes=len(source), outputBytes=len(wire),
                        source=sha256(source).hexdigest(), answers=sha256(wire).hexdigest())


def ordered(round_):
    """Rotate positions and reverse the second half of a 12-round block."""
    index = round_ % len(GROUPS)
    slots = GROUPS[index:] + GROUPS[:index]
    return slots[::-1] if round_ // len(GROUPS) % 2 else slots


def observe():
    engine = engine_digest()
    files, rows = examples.examples()
    expected, bad = examples.reference(files, rows)
    reasons = examples.validate(expected, bad)
    with TemporaryDirectory() as path, chdir(path):
        for name, text in files.items():
            Path(name).write_bytes(text)
        work = {n: _control(files, rows, expected, bad, n) for n in COPIES}
        records = []
        for metric, count in SAMPLES.items():
            for i in range(count):
                for copies, window in ordered(i):
                    output = _Digest()
                    data, spec = work[copies]
                    number = _run(["decide", *files, "--window", str(window)], data, output, metric)
                    digest = output.digest.hexdigest()
                    if digest != spec["answers"] or output.size != spec["outputBytes"]:
                        raise ValueError("CLI output changed")
                    records.append(dict(metric=metric, round=i, copies=copies, window=window,
                                        reading=number, answers=digest))
    return dict(engine=engine, reasons=reasons, controls=[work[n][1] for n in COPIES], records=records)


def summarize(data, engine):
    files, rows = examples.examples()
    expected, bad = examples.reference(files, rows)
    if data["engine"] != engine or data["reasons"] != examples.validate(expected, bad):
        raise ValueError("unexpected engine or decisions")
    controls = {}
    for n, group in zip(COPIES, data["controls"], strict=True):
        source = ("\n".join(rows) + "\n").encode() * n
        if (group["rows"] != len(rows) * n or group["inputBytes"] != len(source)
                or group["source"] != sha256(source).hexdigest()
                or group["outputBytes"] < group["rows"] or len(group["answers"]) != 64):
            raise ValueError("changed stream")
        controls[n] = group
    measurements = {(n, w): {key: [] for key in SAMPLES} for n, w in GROUPS}
    order = ((m, i, n, w) for m, count in SAMPLES.items() for i in range(count)
             for n, w in ordered(i))
    for row, (m, i, n, w) in zip(data["records"], order, strict=True):
        if (row["metric"], row["round"], row["copies"], row["window"]) != (m, i, n, w):
            raise ValueError("unexpected sample order")
        if row["answers"] != controls[n]["answers"] or type(row["reading"]) is not int or row["reading"] <= 0:
            raise ValueError("invalid sample")
        measurements[n, w][m].append(row["reading"])
    results = []
    for (n, w), metrics in measurements.items():
        results.append(dict(rows=controls[n]["rows"], window=w,
                            medianNs=median(metrics["ns"]), p95Ns=max(metrics["ns"]),
                            peakBytes=median(metrics["peakBytes"])))
    return dict(controls=data["controls"], reasons=data["reasons"], samples=SAMPLES, results=results)


if __name__ == "__main__":
    print(json.dumps(observe(), sort_keys=True))
