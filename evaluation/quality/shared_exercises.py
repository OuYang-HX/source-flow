"""Source-only observations on explicitly contracted classroom drawing lanes."""
from __future__ import annotations

import argparse
from collections import Counter, OrderedDict
import json
from pathlib import Path
from time import perf_counter_ns

from .shared_cases import NAMED, SELECTORS, digest, encoded, freeze, population, require, scope, source_id
from .shared_judge import grade, tally

FROZEN = "c25a042057611a5007d840aeca33bcd7c2e99e33a0f442d450b82967dc2c9384"


def _inventory():
    from . import classroom_positions

    q, y = freeze()
    return dict(questions=digest(q), labels=digest(y), **classroom_positions.inventory(population(q), SELECTORS),
                cells=scope(), named362=sorted(NAMED), count=len(q), classes=Counter(str(r["cwe"]) for r in y),
                positive=sum(r["changed"] is True for r in y), negative=sum(r["changed"] is False for r in y),
                guards=sum(r["changed"] is None for r in y), invalid=sum(r["invalid"] for r in y),
                schedules=sum(len(v["requests"]) for v in q), localBalances=sum(len(v["balances"]) for v in q),
                comparisonWords=sum(r["maximal"] for r in y if r["changed"] is not None),
                differingWords=sum(r["deviating"] or 0 for r in y))


def manifest():
    registration = _inventory()
    require(digest(registration) == FROZEN, "changed shared drawing exercises")
    return registration


def collect(inputs):
    from . import classroom_positions
    return classroom_positions.collect(inputs, SELECTORS)


def _ask(view, q, reverse):
    file = q["file"]

    def questions(items, observe):
        rows = [observe(i, items[i]) for i in (reversed(range(len(items))) if reverse else range(len(items)))]
        return rows[::-1] if reverse else rows

    def graph(i, item):
        return view.at(file, **item["routine"]["byteOffset"], facts="control")

    def schedules(i, item):
        return view.assess(file, **item["site"]["byteOffset"], fact="interleavings", contract=item["contract"])

    def balance(i, item):
        return view.assess(file, **q["locations"][i]["routine"]["byteOffset"], fact="event_balance", contract=item)

    groups = [("graphs", q["locations"], graph), ("schedules", q["requests"], schedules),
              ("balances", q["balances"], balance)]
    return {name: questions(items, function)
            for name, items, function in (reversed(groups) if reverse else groups)}


def _measure(questions, reverse):
    from jstring import Inspector

    first, changes, cache, costs = {}, [], OrderedDict(), Counter()
    for q in reversed(questions) if reverse else questions:
        key = source_id(q)
        view = cache.pop(key, None)
        if view is None:
            start = perf_counter_ns()
            view = Inspector({q["file"]: q["source"]})
            costs.update(views=1, viewsNs=perf_counter_ns() - start)
        cache[key] = view
        if len(cache) > 12:
            cache.popitem(last=False)
        start = perf_counter_ns()
        item = _ask(view, q, reverse)
        costs.update(questions=1, queries=sum(map(len, item.values())), firstNs=perf_counter_ns() - start)
        start = perf_counter_ns()
        again = _ask(view, q, not reverse)
        costs.update(repeatNs=perf_counter_ns() - start)
        first[q["id"]] = item
        if item != again:
            changes.append(dict(id=q["id"], repeated=again))
    return first, changes, costs


def observe(questions, reverse=False):
    answers, instability, _ = _measure(questions, reverse)
    require(not instability, "inconsistent immediate repetition")
    return answers


def _save(folder, name, data):
    if folder is not None:
        with (folder / (name + ".json")).open("xb") as f:
            f.write(encoded(data))


def lock(directory):
    from . import classroom_positions

    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=False)
    q, y = freeze()
    registration = manifest()
    for key, value in (("questions", q), ("labels", y), ("inputs", population(q)), ("manifest", registration)):
        _save(folder, key, value)
    (folder / "selectors.yml").write_bytes(classroom_positions.render(SELECTORS))
    return registration


def run(out=None):
    from evaluation.cwe.replay import engine_digest

    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
    registration, engine = manifest(), engine_digest()
    _save(out, "manifest", registration)
    q, _ = freeze()
    t = perf_counter_ns()
    hits = collect(population(q))
    costs = dict(selectionNs=perf_counter_ns() - t)
    _save(out, "hits", hits)
    first, changes, costs["forward"] = _measure(q, False)
    _save(out, "first", first)
    reverse, alternate, costs["reverse"] = _measure(q, True)
    _save(out, "reverse", reverse)
    stability = dict(immediate=changes, reverseImmediate=alternate, reversed=sorted(
        key for key in first if first[key] != reverse[key]))
    _save(out, "stability", stability)
    t = perf_counter_ns()
    additions, report = tally(first, hits)
    require((additions, report) == tally(reverse, hits) or stability["reversed"], "changed grading")
    costs.update(scoreNs=perf_counter_ns() - t)
    require(engine == engine_digest(), "engine changed during replay")
    result = dict(engine=engine, manifest=registration, additions=[] if any(stability.values()) else additions,
                  report=report, stability=stability)
    _save(out, "report", result)
    _save(out, "timings", costs)
    return dict(result, hits=hits, first=first)


def verify(directory):
    def read(key):
        return json.loads((Path(directory) / (key + ".json")).read_bytes())

    first, reverse, hits = read("first"), read("reverse"), read("hits")
    report, stability = read("report"), read("stability")
    require(read("manifest") == report["manifest"] == manifest(), "changed questions")
    require(first == reverse and stability == report["stability"] and not any(stability.values()), "unstable answers")
    require((report["additions"], report["report"]) == tally(first, hits) == tally(reverse, hits),
            "different scores")
    return dict(engine=report["engine"], answers=digest(first), hits=digest(hits), report=digest(report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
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
