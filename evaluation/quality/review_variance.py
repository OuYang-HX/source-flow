"""Follow-up for edit workloads with long wall-clock tails.

Keep earlier measurements. Report elapsed and process CPU time on the same
call, with collection counts as diagnostics. No samples are discarded.
"""
from __future__ import annotations

import argparse
import gc
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time

from . import review_cost
from .replay import _check, _json


CASES = [list(case) for case in review_cost.SETS if case[0] == "java"
         and case[1] in {"local", "all-edited", "mapped"}]


def _collections():
    return [gen["collections"] for gen in gc.get_stats()]


def _cases(include_python, all_modes=False):
    if all_modes:
        return [list(case) for case in review_cost.SETS]
    if not include_python:
        return CASES
    return CASES + [["py", *case[1:]] for case in CASES]


def _worker(tree, rounds, index, include_python=False, all_modes=False):
    import jstring
    from jstring.review import review
    from evaluation.cwe.replay import engine_digest
    _check(Path(jstring.__file__).resolve().parent == (tree / "jstring").resolve(), "wrong worker")
    engine = engine_digest()
    results = []
    for case in _cases(include_python, all_modes):
        _, digest = review_cost.observe(review, case)
        results.append(dict(case=case, evidence=digest, rows=[]))
    for i in range(rounds):
        offset = (i+index) % len(results)
        for result in results[offset:] + results[:offset]:
            case = result["case"]
            old, new, kwargs = review_cost.generate(*case)
            gc.collect()
            before = _collections()
            wall = time.perf_counter_ns()
            cpu = time.process_time_ns()
            observed = review(old, new, **kwargs)
            cpu = time.process_time_ns()-cpu
            wall = time.perf_counter_ns()-wall
            delta = [x-y for x, y in zip(_collections(), before, strict=True)]
            _check(review_cost._verify(observed, case[1], case[2]) == result["evidence"],
                   "changed answer")
            del observed
            result["rows"].append([wall, cpu, delta])
    _check(engine_digest() == engine, "engine changed during measurements")
    return dict(engine=engine, cases=results)


def summarize(pairs, *, include_python=False, all_modes=False):
    _check(len(pairs) >= 2 and len(pairs) % 2 == 0, "unbalanced measurements")
    engines = {k: {p[k]["engine"] for p in pairs} for k in ("base", "head")}
    _check(all(len(v) == 1 for v in engines.values()) and engines["base"] != engines["head"],
           "different engines required")
    work = []
    expected = _cases(include_python, all_modes)
    for n, case in enumerate(expected):
        hashes = set()
        stats = dict(case=case)
        for side in ("base", "head"):
            rows = []
            for p in pairs:
                cases = p[side]["cases"]
                _check([c["case"] for c in cases] == expected, "different workloads")
                hashes.add(cases[n]["evidence"])
                rows.extend(cases[n]["rows"])
            total = len(rows)
            stats[side] = dict(n=total, collections=[sum(x) for x in zip(*(r[2] for r in rows), strict=True)])
            for dim, field in enumerate(("wall", "cpu")):
                x = sorted(r[dim] for r in rows)
                _check(total and x[0] > 0, "nonpositive time")
                stats[side][field] = dict(medianMs=round(statistics.median(x)/1e6, 3),
                                          p95Ms=round(x[math.ceil(.95*total)-1]/1e6, 3))
        _check(len(hashes) == 1 and stats["base"]["n"] == stats["head"]["n"], "incomparable samples")
        stats["evidence"] = hashes.pop()
        work.append(stats)
    return work


def run(before, after, workers=12, rounds=18, *, include_python=False, all_modes=False):
    _check(workers % 2 == 0 and workers >= 2 and rounds > 0, "choose even pairs and positive rounds")
    paths = dict(base=before.resolve(), head=after.resolve())
    pairs = []
    for i in range(workers):
        pair = {}
        for key in list(paths)[::(-1 if i % 2 else 1)]:
            cmd = [sys.executable, "-E", "-B", "-c",
                   "import sys;sys.path.insert(0,sys.argv[1]);import jstring;sys.path.pop(0);"
                   "from pathlib import Path;from evaluation.quality.review_variance import _worker;"
                   "import json;print(json.dumps(_worker(Path(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]),"
                   "bool(int(sys.argv[4])),bool(int(sys.argv[5])))))",
                   str(paths[key]), str(rounds), str(i), str(int(include_python)), str(int(all_modes))]
            pair[key] = json.loads(subprocess.check_output(cmd, timeout=180))
        pairs.append(pair)
    return dict(pairs=pairs, stats=summarize(pairs, include_python=include_python, all_modes=all_modes))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    cli.add_argument("--workers", type=int, default=12)
    cli.add_argument("--rounds", type=int, default=18)
    cli.add_argument("--include-python", action="store_true")
    cli.add_argument("--all-modes", action="store_true", help="include all ten Java and Python review modes")
    print(_json(run(**vars(cli.parse_args()))).decode().strip())
