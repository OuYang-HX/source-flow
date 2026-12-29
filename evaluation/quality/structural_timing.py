"""Separate parse, first and repeated query costs. No target is executed."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import statistics
import sys
from time import perf_counter_ns

from jstring import Inspector
from . import structural
from .replay import _check, _json


def _examples(key, rows, policy):
    if key == "declared_truth":
        for x in rows[0]:
            yield x["file"], x["source"], x["span"], None
        return
    for row in rows:
        if key == "array_ownership":
            yield (row["file"], row["source"], (row["site"]["start"], row["site"]["end"]),
                   dict(source=structural._span(row["parameter"] or row["field"])))
            continue
        if key == "invocations":
            req = None if row["budget"] is None else dict(maximum=row["budget"])
            yield row["file"], row["source"], (row["start"], row["end"]), req
            continue
        file, src, start, end = row["query"]
        if key in {"boxing", "path_counts"}:
            req = policy
        elif key == "number_formats":
            req = dict(expected=row["checks"][0][0]) if row["checks"] else None
        else:
            req = dict(models=row["checks"][0][0])
        yield file, src, (start, end), req


def _run(key, examples):
    times = [0, 0, 0]
    results = []
    for file, src, span, requirement in examples:
        started = perf_counter_ns()
        inspector = Inspector({file: src})
        ready = perf_counter_ns()
        if requirement is None:
            a = inspector.at(file, *span, facts=key)
            again = perf_counter_ns()
            b = inspector.at(file, *span, facts=key)
        else:
            a = inspector.assess(file, *span, fact=key, contract=requirement)
            again = perf_counter_ns()
            b = inspector.assess(file, *span, fact=key, contract=requirement)
        end = perf_counter_ns()
        _check(a == b, "inconsistent proof in warm snapshot")
        results.append(a)
        times[0] += ready - started
        times[1] += again - ready
        times[2] += end - again
    return times, sha256(json.dumps(results, sort_keys=True).encode()).hexdigest()


def run(count):
    _check(1 <= count <= 40, "choose 1 to 40 repeats")
    policy, suites = structural.manifest()
    packets = {}
    for key in ("declared_truth", "array_ownership", "path_counts", "boxing", "invocations",
                "number_formats", "data_models"):
        rows = structural.selected(key, suites[key])
        cases = list(_examples(key, rows, policy[key]))
        _check(len(cases) == suites[key]["sites"], "missing benchmark sites")
        _, original = _run(key, cases)
        samples = []
        for _ in range(count):
            times, digest = _run(key, cases)
            _check(digest == original, "inconsistent observation across repeats")
            samples.append(times)
        medians = [round(statistics.median(col) / 1e6, 3) for col in zip(*samples)]
        packets[key] = dict(sites=len(cases), answers=original, samplesNs=samples, medianMs=medians)
    return dict(protocol=structural.PROTOCOL, engineSha256=structural.engine_digest(),
                order=["snapshot", "first", "repeat"], iterations=count, samples=packets)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=12)
    args = parser.parse_args()
    sys.stdout.buffer.write(_json(run(args.repeats)))
