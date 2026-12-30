"""Paired CLI and Tree-sitter entry selection costs on the registered functions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from .replay import _check, _json
from .totals_study import LOCK, panel, registration, select, _sha

PAIRS = 16


def measure(binary, path):
    with registration():
        cases = list(panel.frozen())
    rows = [c for c, _ in cases]
    expected = [s for _, s in cases]
    modes = {"single": lambda: list(map(panel.locate, rows)), "batched": lambda: select(binary)}
    with path.open("xb") as stream:
        for n in range(-1, PAIRS):
            for name in (tuple(modes) if n % 2 == 0 else tuple(modes)[::-1]):
                start = perf_counter_ns()
                result = modes[name]()
                elapsed = perf_counter_ns() - start
                trial = dict(pair=n, mode=name, ns=elapsed,
                             positions=_sha(panel.lines(result).encode()), panel=LOCK)
                stream.write(json.dumps(trial, sort_keys=True).encode() + b"\n")
                stream.flush()
                _check(result == expected, "anchor drift")


def summarize(path):
    rows = list(map(json.loads, path.read_bytes().splitlines()))
    _check(len(rows) == (PAIRS + 1) * 2, "incomplete trial")
    digest = _sha((panel.OUT / "selection.jsonl").read_bytes())
    ratios = []
    series = {"single": [], "batched": []}
    for i, row in enumerate(rows):
        n = i // 2 - 1
        name = "batched" if (i + n) % 2 else "single"
        _check(row["pair"] == n and row["mode"] == name and row["positions"] == digest
               and row["panel"] == LOCK and type(row["ns"]) is int and row["ns"] > 0, "invalid trial")
        if n >= 0:
            series[name].append(row["ns"])
            if i % 2:
                ratios.append(series["single"][-1] / series["batched"][-1])
    return dict(pairs=PAIRS, medianMs={k: median(v) / 1e6 for k, v in series.items()},
                medianRatio=median(ratios), faster=sum(x > 1 for x in ratios))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--scanner")
    args = cli.parse_args()
    if args.scanner:
        measure(args.scanner, args.file)
    print(_json(summarize(args.file)).decode().strip())
