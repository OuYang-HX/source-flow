"""Three-way synthetic context-pages comparison using the page_cost protocol."""
import argparse
import gc
import time
import tracemalloc
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from . import page_cost as cost

ARMS = (cost.ARMS[0], "memory", cost.ARMS[1])
ORDERS = tuple(permutations(ARMS)) * 2
_load = cost.load


def load(baseline, candidate):
    clis, pages, hashes = _load(baseline, candidate)
    hashes["modes"] = cost.fingerprint(Path(__file__))
    clis["memory"] = clis["spool"]
    return {arm: (cli, arm) for arm, cli in clis.items()}, pages, hashes


def arguments(cli, arm):
    parser = argparse.ArgumentParser()
    cli.add_review(parser.add_subparsers())
    argv = ["review", "--units", "--format", "context-pages",
            "--context-bytes", str(cost.BUDGET)]
    if arm == "spool":
        argv.append("--spool-pages")
    args = parser.parse_args([*argv, "canvas.py"])
    if arm != "join" and args.spool_pages is not (arm == "spool"):
        raise ValueError("unexpected page mode")
    return args


def measure(mode, report, peak):
    cli, arm = mode
    args = arguments(cli, arm)
    pair = SimpleNamespace(after={}, base_id=None, head_id="canvas")
    sink = cost.Sink()
    with patch("jstring.git_snapshot.read_pair", lambda *a, **kw: pair), \
            patch("jstring.review.review", lambda *a, **kw: report), \
            patch("sys.stdout", SimpleNamespace(buffer=sink)):
        gc.collect()
        if tracemalloc.is_tracing():
            raise RuntimeError("disable external allocation tracing")
        if peak:
            tracemalloc.start()
            try:
                status = cli._run(args)
                metrics = dict(peak_bytes=tracemalloc.get_traced_memory()[1])
            finally:
                tracemalloc.stop()
        else:
            cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            status = cli._run(args)
            elapsed = time.perf_counter_ns() - start
            metrics = dict(wall_ns=elapsed, cpu_ns=time.process_time_ns() - cpu)
    if status != 0:
        raise ValueError("CLI failed")
    return dict(output=sink.result(), **metrics)


def protocol():
    # The original single-process driver calls each timed group a "pair".
    # Keep that wire key for compatibility, with three rows per group here.
    return patch.multiple(cost, ARMS=ARMS, ORDERS=ORDERS, load=load, measure=measure)


if __name__ == "__main__":
    with protocol():
        cost.main()
