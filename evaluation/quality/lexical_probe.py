"""Paired offline timing for the two opt-in, repeated observation workloads.

Use trusted engine checkouts and the frozen Go fixture directory. The parsed
inputs are bytes only. Timings and process order are published separately from
the portable answer fingerprints. A changed answer invalidates a speed claim.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
import sys


_INNER = r'''
from evaluation.quality import paired_lint as lint, units_of_text as units
from jstring import Inspector
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
import gc
import json
import sys

manifest, sources = lint.panel("go", Path(sys.argv[1]))
if sha256(lint.encode(manifest)).hexdigest() != lint.LOCKS["go"]:
    raise ValueError("unexpected Go positions")
cases = [x for x in units.fixtures() if x["group"] == "documents"]

def measure(kind):
    gc.collect()
    if kind == "go":
        file = manifest["file"]
        spans = [s["span"] for s in manifest["sites"]]
        source = sources["original"][0].decode()
        def get():
            return [view.at(file, *pair, facts="shift_operands") for pair in spans]
        start = perf_counter_ns()
        view = Inspector({file: source})
    else:
        def get():
            return [views[x["file"],x["source"]].measure_text(
                    x["file"], *x["selected"], required_unit=x["document"]) for x in cases]
        start = perf_counter_ns()
        views = {(file, code): Inspector({file: code}) for file, code in
                 dict.fromkeys((x["file"], x["source"]) for x in cases)}
    a = get()
    mid = perf_counter_ns()
    b = get()
    end = perf_counter_ns()
    if a != b or len(a) != (87 if kind == "go" else 72):
        raise ValueError("unstable measurement")
    return [(mid-start)/1e6, (end-mid)/1e6, sha256(lint.encode(a)).hexdigest()]

def trial():
    return {k:measure(k) for k in ("go","units")}

trial()
print(json.dumps([trial() for _ in range(3)]))
'''


def compare(base: Path, head: Path, go: Path):
    if base.resolve() == head.resolve():
        raise ValueError("two different code directories required")
    paths = dict(base=base.resolve(), head=head.resolve())
    for name in ("units_of_text", "independent_lint", "paired_lint"):
        if len({sha256((p/"evaluation"/"quality"/(name+".py")).read_bytes()).digest()
                for p in paths.values()}) != 1:
            raise ValueError(f"different benchmark helper {name}")
    observations = {key: [] for key in paths}
    for i in range(8):
        for key in list(paths)[::1 if i % 2 == 0 else -1]:
            packet = subprocess.check_output(
                [sys.executable, "-E", "-B", "-c", _INNER, str(go.resolve())],
                cwd=paths[key], timeout=90)
            observations[key].extend(json.loads(packet))
    summary = {}
    for kind in ("go", "units"):
        digests = {row[kind][2] for batch in observations.values() for row in batch}
        if len(digests) != 1:
            raise ValueError("changed responses for "+kind)
        summary[kind] = dict(sha256=digests.pop())
        for key, batch in observations.items():
            if len(batch) != 24:
                raise ValueError("incomplete timing samples")
            stats = {}
            for i, mode in enumerate(("fresh", "repeat")):
                times = sorted(row[kind][i] for row in batch)
                stats[mode] = dict(medianMs=round(median(times), 3), p95Ms=round(times[22], 3))
            summary[kind][key] = stats
    return dict(summary=summary, samples=observations)


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "head", "go"):
        parser.add_argument(key, type=Path)
    print(json.dumps(compare(**vars(parser.parse_args())), indent=2))


if __name__ == "__main__":
    main()
