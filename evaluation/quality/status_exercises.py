"""Replay a registered drawing-status panel through public source observations."""
from __future__ import annotations

import argparse
from collections import Counter, OrderedDict
import json
from pathlib import Path
from time import perf_counter_ns

from .status_cases import SELECTORS, digest, encoded, freeze, population, require, source_id
from .status_judge import grade, tally

FROZEN = "147649a06daaccd1c8611bc10958ed333b40aedb02a0662aa7e0b38fbae714d1"


def _inventory():
    from . import classroom_positions

    q, y = freeze()
    return dict(questions=digest(q), labels=digest(y), **classroom_positions.inventory(population(q), SELECTORS),
                count=len(q), classes=Counter(str(r["cwe"]) for r in y),
                positive=sum(r["changed"] is True for r in y), negative=sum(r["changed"] is False for r in y),
                guards=sum(r["changed"] is None for r in y), stress=sum(r["stress"] for r in y),
                fullDomainRows=sum(len(r["paths"]) for r in y),
                comparedRows=sum(len(r["paths"]) for r in y if r["changed"] is not None),
                divergentRows=sum(len(r["wrong"] or []) for r in y),
                jsControls=sum("booleanInputs" in item["contract"] for item in q),
                values=sum(len(item["literals"]) for item in q))


def manifest():
    data = _inventory()
    require(digest(data) == FROZEN, "changed registration")
    return data


def collect(inputs):
    from . import classroom_positions
    return classroom_positions.collect(inputs, SELECTORS)


def _ask(view, q, reverse):
    file, fn, spec = q["file"], q["function"]["byteOffset"], q["contract"]
    keys = ["graph", "exit", "values"]
    if "booleanInputs" in spec:
        keys.append("plain")
    answers = {}
    for key in reversed(keys) if reverse else keys:
        if key == "graph":
            answers[key] = view.at(file, **fn, facts="control")
        elif key == "values":
            sites = q["literals"]
            values = [view.at(file, **s["byteOffset"], facts="value")
                      for s in (reversed(sites) if reverse else sites)]
            answers[key] = values[::-1] if reverse else values
        else:
            contract = spec if key == "exit" else {k: v for k, v in spec.items() if k != "booleanInputs"}
            answers[key] = view.assess(file, **fn, fact="guarded_events", contract=contract)
    return answers


def _measure(questions, reverse):
    from jstring import Inspector

    answers, differences, cache, timings = {}, [], OrderedDict(), Counter()
    for q in reversed(questions) if reverse else questions:
        key = source_id(q)
        view = cache.pop(key, None)
        if view is None:
            t = perf_counter_ns()
            view = Inspector({q["file"]: q["source"]})
            timings.update(views=1, viewsNs=perf_counter_ns() - t)
        cache[key] = view
        if len(cache) > 12:
            cache.popitem(last=False)
        t = perf_counter_ns()
        first = _ask(view, q, reverse)
        timings.update(questions=1, queries=2 + len(q["literals"]) + int("plain" in first),
                       firstNs=perf_counter_ns() - t)
        t = perf_counter_ns()
        second = _ask(view, q, not reverse)
        timings.update(repeatNs=perf_counter_ns() - t)
        answers[q["id"]] = first
        if first != second:
            differences.append(dict(id=q["id"], repeated=second))
    return answers, differences, timings


def observe(questions, reverse=False):
    result, unstable, _ = _measure(questions, reverse)
    require(not unstable, "changed immediate observations")
    return result


def _save(out, key, item):
    if out is not None:
        with (out / (key + ".json")).open("xb") as f:
            f.write(encoded(item))


def lock(directory):
    from . import classroom_positions

    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=False)
    q, y = freeze()
    registration = manifest()
    for key, item in (("manifest", registration), ("questions", q), ("labels", y), ("inputs", population(q))):
        _save(folder, key, item)
    (folder / "selectors.yml").write_bytes(classroom_positions.render(SELECTORS))
    return registration


def run(out=None):
    from evaluation.cwe.replay import engine_digest

    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
    registration, engine = manifest(), engine_digest()
    q, _ = freeze()
    _save(out, "manifest", registration)
    start = perf_counter_ns()
    hits = collect(population(q))
    costs = dict(selectionNs=perf_counter_ns() - start)
    _save(out, "hits", hits)
    first, changed, costs["forward"] = _measure(q, False)
    _save(out, "first", first)
    reverse, changed_again, costs["reverse"] = _measure(q, True)
    _save(out, "reverse", reverse)
    stability = dict(immediate=changed, reverseImmediate=changed_again,
                     reversed=sorted(k for k in first if first[k] != reverse[k]))
    _save(out, "stability", stability)
    start = perf_counter_ns()
    additions, report = tally(first, hits)
    require((additions, report) == tally(reverse, hits) or stability["reversed"], "unstable scoring")
    costs.update(scoreNs=perf_counter_ns() - start)
    require(engine == engine_digest(), "engine changed during observation")
    result = dict(manifest=registration, engine=engine, report=report, stability=stability,
                  additions=[] if any(stability.values()) else additions)
    _save(out, "report", result)
    _save(out, "timings", costs)
    return dict(result, hits=hits, first=first)


def verify(directory):
    def get(key):
        return json.loads((Path(directory) / (key + ".json")).read_bytes())

    first, reverse, hits = get("first"), get("reverse"), get("hits")
    report, stability = get("report"), get("stability")
    require(report["manifest"] == manifest() == get("manifest"), "changed panel")
    require(stability == report["stability"] and not any(stability.values()) and first == reverse,
            "unstable responses")
    require((report["additions"], report["report"]) == tally(first, hits) == tally(reverse, hits),
            "different score")
    return dict(engine=report["engine"], answers=digest(first), hits=digest(hits), report=digest(report))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("freeze", "run", "verify"))
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    if args.action == "run":
        data = run(args.directory)
        result = dict(engine=data["engine"], cells=len(data["additions"]), grades=data["report"]["grades"],
                      transport=data["report"]["transport"]["totals"])
    elif args.action == "freeze":
        result = lock(args.directory)
    else:
        result = verify(args.directory)
    print(encoded(result).decode().strip())


if __name__ == "__main__":
    main()
