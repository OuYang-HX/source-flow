"""Compare two trusted copies of Source Flow on the same in-memory workload.

Only the analysis implementations and this repository's benchmark helpers
are imported. The generated programs are inputs to the parser only.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import statistics
import subprocess
import sys

_INNER = r'''
import gc
from hashlib import sha256
import json
from time import perf_counter_ns
from evaluation.bench_dataflow import fixture
from evaluation.bench_incremental import fixture as edit
from jstring import Inspector
from jstring.review import review

files, spans = fixture()
pr = edit(100, "state")

def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

def inspect(facts):
    gc.collect()
    start = perf_counter_ns()
    view = Inspector(files)
    def get():
        return [view.at_many(fn, spans[fn], facts=facts) for fn in files]
    ans = get()
    again = perf_counter_ns()
    rep = get()
    end = perf_counter_ns()
    if ans != rep or len(ans) != 150:
        raise ValueError("inconsistent query set")
    for batch in ans:
        if len(batch) != 2 or not all(f["complete"] for row in batch for f in row["facts"].values()):
            raise ValueError("unexpected query coverage")
        if facts.startswith("state") and [row["facts"]["state"]["value"] for row in batch] != [4, [7, 9]]:
            raise ValueError("unexpected query response")
    return [(again-start)*1e-6, (end-again)*1e-6, digest(ans)]

def measure():
    row = {key: inspect(key) for key in ("state,constraints", "reachability")}
    gc.collect()
    start = perf_counter_ns()
    report = review(*pr, facts="state")
    end = perf_counter_ns()
    if report["summary"]["byStatus"] != {"changed": 1, "unchanged": 99}:
        raise ValueError("incremental results changed")
    row["pr"] = [(end-start)*1e-6, None, digest(report["items"])]
    return row

measure()
print(json.dumps([measure() for _ in range(3)]))
'''


def stats(samples):
    if len(samples) != 2 or any(len(group) != 24 for group in samples.values()):
        raise ValueError("expect 24 measures for each copy")
    out = {}
    for mode in ("state,constraints", "reachability", "pr"):
        if len({row[mode][2] for group in samples.values() for row in group}) != 1:
            raise ValueError(f"semantic disagreement for {mode}")
        out[mode] = {}
        for key, group in samples.items():
            values = []
            for dim in range(1 if mode == "pr" else 2):
                series = sorted(row[mode][dim] for row in group)
                values.append(dict(median=round(statistics.median(series), 3), p95=round(series[22], 3)))
            out[mode][key] = values
    return out


def compare(base, head):
    paths = dict(base=base.resolve(), head=head.resolve())
    if paths["base"] == paths["head"]:
        raise ValueError("expected two separate directories")
    for name in ("bench_dataflow", "bench_incremental"):
        if len({sha256((p / "evaluation" / f"{name}.py").read_bytes()).digest() for p in paths.values()}) != 1:
            raise ValueError(f"different benchmark helper {name}")
    samples = {k: [] for k in paths}
    for i in range(8):
        for key in list(paths)[::1 if i % 2 == 0 else -1]:
            encoded = subprocess.check_output([sys.executable, "-E", "-B", "-c", _INNER],
                                              cwd=paths[key], timeout=90)
            samples[key].extend(json.loads(encoded))
    return dict(samples=samples, stats=stats(samples))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("head", type=Path)
    result = compare(**vars(cli.parse_args()))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
