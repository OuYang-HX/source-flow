"""Paired edit workload. Source strings are never executed or imported."""
from __future__ import annotations

import argparse
import gc
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import statistics
import subprocess
import sys
from time import perf_counter_ns
import tracemalloc

from .replay import _check, _json


SETS = (("java", "mapped", 64), ("py", "mapped", 64),
        ("java", "paired", 128), ("py", "paired", 128),
        ("java", "units", 64), ("py", "units", 64),
        ("java", "local", 64), ("py", "local", 64),
        ("java", "all-edited", 32), ("py", "all-edited", 32))


def generate(language, mode, count):
    java = language == "java"
    local = mode == "local"
    helper = "Ruler.java" if java else "ruler.py"
    source = (b"class Ruler{static int draw(int n){return n+2;}}" if java
              else b"def draw(n): return n+2\n")
    call = "mark+2" if local else ("Ruler.draw(mark)" if java else "draw(mark)")
    files, records = {}, []
    for i in range(count):
        file = f"Card{i}.{language}"
        if java:
            body = f"class Card{i}{{static int width(){{int mark={i};return {call};}}}}"
        else:
            body = ("" if local else "from ruler import draw\n") + f"def width{i}():\n mark={i}\n return {call}\n"
        raw = files[file] = body.encode()
        pos = raw.index(call.encode())
        site = dict(text=call, range=dict(byteOffset=dict(start=pos, end=pos+len(call))))
        records.append(dict(file=file, ruleId="layout", metaVariables=dict(single=dict(W=site)), **site))
    files[helper] = source
    head = dict(files)
    head[helper] = source.replace(b"+2", b"+3")
    if mode == "all-edited":
        for file in files:
            if file != helper:
                head[file] = files[file].replace(b"mark=", b"mark=1+")
    options = dict(facts="state", include_values=True)
    if mode in {"mapped", "paired"}:
        options.update(after_records=records, captures="W")
        if mode == "paired":
            options.update(before_records=records)
    return files, head, options


def _verify(result, mode, count):
    expected = ({"changed": count+1} if mode == "all-edited" else
                {"changed": 1, "unchanged": count} if mode == "local" else
                {"changed": 1, "impacted": count} if mode == "units" else {"impacted": count})
    _check(result["summary"]["byStatus"] == expected, "wrong review decisions")
    for row in result["items"]:
        f = row["file"]
        if not f.startswith("Card"):
            continue
        i = int(f[4:f.index(".")])
        delta = 0 if mode == "local" else 2 if mode == "all-edited" else 1
        for k, value in (("before", i+2), ("after", i+2+delta)):
            fact = row[k]["facts"]["state"]
            _check(fact["complete"] and fact["value"] == value, "stale dependent value")
    return sha256(_json(result)).hexdigest()


def observe(review, case, *, memory=False):
    lang, mode, count = case
    old, new, kwargs = generate(*case)
    gc.collect()
    if memory:
        tracemalloc.start()
    try:
        start = perf_counter_ns()
        result = review(old, new, **kwargs)
        elapsed = perf_counter_ns()-start
        if memory:
            peak = tracemalloc.get_traced_memory()[1]
    finally:
        if memory:
            tracemalloc.stop()
    return (peak if memory else elapsed), _verify(result, mode, count)


def _worker(tree, rounds):
    # Load the tool only from the selected checkout. The workload and
    # expected results always come from this single driver.
    import jstring
    from jstring.review import review
    from evaluation.cwe.replay import engine_digest
    _check(Path(jstring.__file__).resolve().parent == (tree/"jstring").resolve(), "wrong worker import")
    engine = engine_digest()
    outputs = []
    for case in SETS:
        _, digest = observe(review, case)
        samples = []
        for _ in range(rounds):
            ns, current = observe(review, case)
            _check(current == digest, "unstable edit evidence")
            samples.append(ns)
        peak, current = observe(review, case, memory=True)
        _check(current == digest, "edit evidence changed under allocation tracing")
        outputs.append(dict(case=case, ns=samples, peakBytes=peak, evidence=digest))
    _check(engine == engine_digest(), "changed worker files")
    return dict(engine=engine, observations=outputs)


def summarize(pairs):
    _check(len(pairs) >= 2 and len(pairs) % 2 == 0, "expected balanced worker order")
    for k in ("base", "head"):
        _check(len({p[k]["engine"] for p in pairs}) == 1, "changed engine during timing")
    _check(pairs[0]["base"]["engine"] != pairs[0]["head"]["engine"], "use different engines")
    result = []
    for i, case in enumerate(SETS):
        hashes, groups = set(), {}
        for key in ("base", "head"):
            timing, peaks = [], []
            for pair in pairs:
                rows = pair[key]["observations"]
                _check(len(rows) == len(SETS) and tuple(rows[i]["case"]) == case, "changed workload")
                row = rows[i]
                hashes.add(row["evidence"])
                timing.extend(row["ns"])
                peaks.append(row["peakBytes"])
            values = sorted(timing)
            groups[key] = dict(n=len(values), medianMs=round(statistics.median(values)/1e6, 3),
                               p95Ms=round(values[ceil(.95*len(values))-1]/1e6, 3),
                               medianPeakBytes=statistics.median(peaks))
        _check(len(hashes) == 1 and groups["base"]["n"] == groups["head"]["n"], "changed observations")
        result.append(dict(case=list(case), evidence=hashes.pop(), **groups))
    return result


def compare(base, head, workers=6, rounds=4):
    paths = dict(base=base.resolve(), head=head.resolve())
    _check(base.resolve() != head.resolve() and workers % 2 == 0 and workers >= 2 and rounds >= 1,
           "two versions, positive samples and balanced order required")
    pairs = []
    for i in range(workers):
        pair = {}
        for key in list(paths)[::(1 if i % 2 == 0 else -1)]:
            cmd = [sys.executable, "-E", "-B", "-c",
                   "import sys;sys.path.insert(0,sys.argv[1]);import jstring;sys.path.pop(0);"
                   "from pathlib import Path; from evaluation.quality.review_cost import _worker;"
                   "import json;print(json.dumps(_worker(Path(sys.argv[1]),int(sys.argv[2]))))",
                   str(paths[key]), str(rounds)]
            pair[key] = json.loads(subprocess.check_output(cmd, timeout=180))
        pairs.append(pair)
    return dict(pairs=pairs, stats=summarize(pairs))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("head", type=Path)
    print(_json(compare(**vars(cli.parse_args()))).decode().strip())
