"""Compare PR review of one changed Python function, without executing source.

Run from the checkout with python -B evaluation/bench_incremental.py.
Timings include parsing, solving, comparison and any on-disk cache I/O.
Fixture generation, interpreter startup, validation and output are excluded.
"""
from __future__ import annotations

import argparse
import sys
from contextlib import nullcontext
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jstring.review import review
from jstring.review_cache import _FILE


def fixture(size, facts):
    # Give state a concrete local input so it can prove a finite return value.
    body = "():\n    size = 8\n    return" if facts == "state" else "(size): return"
    units = [f"def width{i}{body} size + {i}\n".encode() for i in range(size)]
    before = {"layout.py": b"".join(units)}
    units[size // 2] = units[size // 2].replace(b" + ", b" - ")
    return before, {"layout.py": b"".join(units)}


def benchmark(size, facts, repeat):
    before, after = fixture(size, facts)
    expected = review(before, after, facts=facts)
    assert expected["summary"]["byStatus"] == {"changed": 1, "unchanged": size - 1}
    wanted = {
        "full": (size, size, 0, 0, 0),
        "off": (size, 1, size - 1, 0, 0),
        "cold": (size, 1, size - 1, 0, 2 * size),
        "warm": (0, 0, size - 1, size + 1, 0),
    }
    if facts == "state":
        del wanted["cold"], wanted["warm"]
    timings = {mode: [] for mode in wanted}
    with TemporaryDirectory() as temp:
        modes = tuple(wanted)
        for iteration in range(repeat + 1):
            # Rotate the order to reduce sensitivity to changes in CPU load.
            first = iteration % len(modes)
            for mode in modes[first:] + modes[:first]:
                folder = Path(temp) / mode if mode in {"cold", "warm"} else None
                if mode == "cold":
                    (folder / _FILE).unlink(missing_ok=True)
                stats = {}
                # Only the reference run bypasses the in-memory unit reuse pass.
                reference = (patch("jstring.review_reuse.reuse", new=lambda *args: None)
                             if mode == "full" else nullcontext())
                with reference:
                    start = perf_counter()
                    result = review(before, after, facts=facts, cache_dir=folder, stats=stats)
                    elapsed = perf_counter() - start
                assert result == expected
                del result
                if not iteration:
                    continue  # Untimed warmup also populates the warm cache.
                observed = tuple(stats[key] for key in ("beforeEvaluated", "afterEvaluated",
                                                        "reused", "cacheHits", "cacheWrites"))
                assert observed == wanted[mode], (facts, size, mode, stats)
                timings[mode].append(elapsed)
    for mode, times in timings.items():
        seconds = median(times)
        print(f"{facts:10} {size:5d} {mode:4} {seconds * 1000:9.3f} {size / seconds:10.0f}"
              + "".join(f" {n:6d}" for n in wanted[mode]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    names = ("parameters", "aliases", "interproc", "state")
    parser.add_argument("--facts", choices=names, help="single analysis to benchmark (default all four)")
    parser.add_argument("--repeat", type=int, default=7, help="timed runs after one warmup")
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    print(f"Median of {args.repeat} runs. Throughput counts function pairs per second.")
    print("full recomputes both snapshots, off uses memory only, cold writes and warm reads the cache.")
    if args.facts in (None, "state"):
        print("state uses memory only. Persistent cache modes are skipped for value-bearing results.")
    print("facts      units mode        ms    pairs/s before  after reused   hits writes")
    for facts in (args.facts,) if args.facts else names:
        for size in (100, 500):
            benchmark(size, facts, args.repeat)


if __name__ == "__main__":
    main()
