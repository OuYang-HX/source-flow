"""Replay one fixed synthetic ticket panel on public statement and binding facts."""
from __future__ import annotations

import argparse
from collections import Counter, OrderedDict
import json
from pathlib import Path
from time import perf_counter_ns

from .ticket_cases import NAMES, SELECTORS, digest, encoded, freeze, population, require, source_id
from .ticket_judge import grade, tally


FROZEN = "6ece1ba1db1019f84d2a37879bc7b5563768be127628d59a0672da9235924b26"


def manifest():
    from . import classroom_positions

    q, y = freeze()
    result = dict(questions=digest(q), labels=digest(y), **classroom_positions.inventory(population(q), SELECTORS),
                  count=len(q), positive=sum(r["changed"] is True for r in y),
                  negative=sum(r["changed"] is False for r in y), guards=sum(r["changed"] is None for r in y),
                  classes=Counter(str(r["cwe"]) for r in y), booleanLane=sum(item["jsBoolean"] for item in q))
    require(digest(result) == FROZEN, "changed ticket panel")
    return result


def collect(inputs):
    from . import classroom_positions
    return classroom_positions.collect(inputs, SELECTORS)


def _ask(view, q, reverse):
    file, span = q["file"], q["site"]["byteOffset"]
    keys = ["control", "ordinary"] + (["boolean"] if q["jsBoolean"] else [])
    answers = {}
    for key in reversed(keys) if reverse else keys:
        if key == "control":
            answers[key] = view.at(file, **span, facts="control")
        elif key == "ordinary":
            answers[key] = view.assess(file, **span, fact="alias_events", contract=q["contract"])
        else:
            spec = dict(q["contract"], booleanInputs=True)
            try:
                answers[key] = view.assess(file, **span, fact="alias_events", contract=spec)
            except ValueError as exc:
                answers[key] = dict(rejected=type(exc).__name__, reason=str(exc))
    return answers


def _measure(questions, reverse):
    from jstring import Inspector

    answers, unstable, views, costs = {}, [], OrderedDict(), Counter()
    for q in reversed(questions) if reverse else questions:
        source = source_id(q)
        view = views.pop(source, None)
        if view is None:
            t = perf_counter_ns()
            view = Inspector({q["file"]: q["source"]})
            costs.update(views=1, viewsNs=perf_counter_ns() - t)
        views[source] = view
        if len(views) > 16:
            views.popitem(last=False)
        t = perf_counter_ns()
        answers[q["id"]] = _ask(view, q, reverse)
        costs["firstNs"] += perf_counter_ns() - t
        t = perf_counter_ns()
        again = _ask(view, q, not reverse)
        costs["repeatNs"] += perf_counter_ns() - t
        if answers[q["id"]] != again:
            unstable.append(dict(id=q["id"], repeat=again))
    return answers, unstable, costs


def observe(questions, reverse=False):
    answers, changes, _ = _measure(questions, reverse)
    require(not changes, "unstable immediate responses")
    return answers


def _save(out, key, payload):
    if out is not None:
        with (out / (key + ".json")).open("xb") as f:
            f.write(encoded(payload))


def lock(out):
    from . import classroom_positions

    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    q, y = freeze()
    for key, rows in (("questions", q), ("labels", y), ("manifest", manifest()), ("inputs", population(q))):
        _save(out, key, rows)
    (out / "selectors.yml").write_bytes(classroom_positions.render(SELECTORS))
    return manifest()


def run(out=None):
    from evaluation.cwe.replay import engine_digest

    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
    inventory = manifest()
    _save(out, "manifest", inventory)
    q, _ = freeze()
    start = perf_counter_ns()
    hits = collect(population(q))
    timing = dict(transportNs=perf_counter_ns() - start)
    _save(out, "hits", hits)
    first, unstable, timing["forward"] = _measure(q, False)
    _save(out, "first", first)
    reverse, changes, timing["reverse"] = _measure(q, True)
    _save(out, "reverse", reverse)
    stability = dict(immediate=unstable, reverseImmediate=changes,
                     reversed=sorted(k for k in first if first[k] != reverse[k]))
    _save(out, "stability", stability)
    t = perf_counter_ns()
    additions, report = tally(first, hits)
    require((additions, report) == tally(reverse, hits) or stability["reversed"], "changed replay points")
    timing["scoreNs"] = perf_counter_ns() - t
    result = dict(engine=engine_digest(), manifest=inventory, stability=stability,
                  additions=additions if not any(stability.values()) else [], report=report)
    _save(out, "report", result)
    _save(out, "timings", timing)
    return dict(result, first=first, hits=hits)


def verify(folder):
    def read(key):
        return json.loads((Path(folder) / (key + ".json")).read_bytes())

    recorded = read("report")
    first, reverse, hits = read("first"), read("reverse"), read("hits")
    require(recorded["manifest"] == manifest() == read("manifest"), "changed panel")
    require(not any(recorded["stability"].values()) and recorded["stability"] == read("stability")
            and first == reverse, "unstable evidence")
    require((recorded["additions"], recorded["report"]) == tally(first, hits) == tally(reverse, hits),
            "different grades")
    return dict(engine=recorded["engine"], report=digest(recorded), first=digest(first), hits=digest(hits))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("freeze", "run", "verify"))
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    if args.action == "freeze":
        result = lock(args.directory)
    elif args.action == "verify":
        result = verify(args.directory)
    else:
        data = run(args.directory)
        result = dict(engine=data["engine"], grades=data["report"]["grades"], pairs=len(data["additions"]),
                      transport=data["report"]["transport"]["totals"], supplemental=data["report"]["supplemental"])
    print(encoded(result).decode().strip())


if __name__ == "__main__":
    main()
