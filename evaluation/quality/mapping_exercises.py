"""Observe one frozen transfer of paper field contracts through typed or public queries."""

from __future__ import annotations

import argparse
from collections import Counter, OrderedDict
import csv
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from .mapping_cases import (
    BASE,
    NAMES,
    OPEN,
    SELECTORS,
    digest,
    encoded,
    freeze,
    population,
    require,
    source_id,
)
from .mapping_judge import grade, tally

FROZEN = "8934e9f8f0234aaa9fba8b834ac8f3856690307a5d0c4540291a0d4c02c6aea9"


def _registration():
    from . import finite_positions

    archive = Path(__file__).with_name("results") / "finite" / "facts.csv"
    raw = archive.read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == BASE, "different prior matrix")
    occupied = {(int(r["cwe"]), r["language"]) for r in csv.DictReader(raw.decode().splitlines())}
    require(OPEN.isdisjoint(occupied), "an existing exercise owns this cell")
    q, y = freeze()
    return dict(
        questions=digest(q),
        labels=digest(y),
        **finite_positions.inventory(population(q), SELECTORS),
        count=len(q),
        positive=sum(r["changed"] is True for r in y),
        negative=sum(r["changed"] is False for r in y),
        guards=sum(r["role"] == "unsupported" for r in y),
        structural=sum(r["role"] == "shape" for r in y),
        roles=Counter(r["role"] for r in y),
        prior=BASE,
        contracts={str(k): v for k, v in NAMES.items()},
        available=sorted(lang for _, lang in OPEN),
    )


def manifest():
    result = _registration()
    require(digest(result) == FROZEN, "changed mapping registration")
    return result


def collect(inputs):
    from . import finite_positions

    return finite_positions.collect(inputs, SELECTORS)


def _ask(view, q, mode):
    try:
        if mode == "public":
            return view.assess(q["file"], **q["site"]["byteOffset"], fact=q["fact"], contract=q["contract"])
        require(mode == "typed", "unexpected mode")
        from jstring.field_mapping import FieldMappingContract, describe
        from jstring.structure import position

        ev = view.evaluator
        file = q["file"]
        span = q["site"]["byteOffset"]
        node = ev.exact_node(file, span["start"], span["end"])
        require(node is not None, "missing function")
        lang = ev.language_of(file)
        fields = tuple((r["source"], r["target"], *r["range"]) for r in q["contract"]["fields"])
        c = FieldMappingContract(file, node, fields)
        reply = describe(view._ensure_flow(), file, node, view._unit(node, lang), contract=c)
        return dict(file=file, language=lang, **position(node), facts={q["fact"]: reply})
    except ValueError as exc:
        return dict(rejected=type(exc).__name__, reason=str(exc))


def _measure(questions, reverse, mode):
    from jstring import Inspector

    views = OrderedDict()
    answers, repeats, cost = {}, {}, []
    for q in reversed(questions) if reverse else questions:
        key, source = q["id"], source_id(q)
        view = views.pop(source, None)
        ctor = None
        if view is None:
            start = perf_counter_ns()
            view = Inspector({q["file"]: q["source"]})
            ctor = perf_counter_ns() - start
        views[source] = view
        if len(views) > 16:
            views.popitem(last=False)
        start = perf_counter_ns()
        first = _ask(view, q, mode)
        before = perf_counter_ns() - start
        # Serialize before the repeat. A mutable cached dictionary cannot repair the first observation.
        answers[key] = json.loads(encoded(first))
        start = perf_counter_ns()
        again = _ask(view, q, mode)
        after = perf_counter_ns() - start
        repeats[key] = json.loads(encoded(again))
        cost.append(dict(id=key, viewNs=ctor, firstNs=before, repeatNs=after))
    return answers, repeats, cost


def observe(questions, reverse=False, *, mode="public"):
    first, again, _ = _measure(questions, reverse, mode)
    require(encoded(first) == encoded(again), "unstable immediate answers")
    return first


def _save(folder, key, value):
    if folder is not None:
        with (folder / (key + ".json")).open("xb") as target:
            target.write(encoded(value))


def lock(out):
    from . import finite_positions

    result = manifest()
    q, y = freeze()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    for key, value in (("questions", q), ("labels", y), ("inputs", population(q)), ("manifest", result)):
        _save(out, key, value)
    (out / "selectors.yml").write_bytes(finite_positions.render(SELECTORS))
    return result


def _comparison(first, reverse):
    require(first.keys() == reverse.keys(), "incomplete observation")
    return sorted(k for k in first if encoded(first[k]) != encoded(reverse[k]))


def _stability(evidence):
    return dict(
        immediate=_comparison(evidence["first"], evidence["repeat"]),
        reverseImmediate=_comparison(evidence["reverse"], evidence["reverse-repeat"]),
        reversed=_comparison(evidence["first"], evidence["reverse"]),
    )


def run(out=None, *, mode="public"):
    from evaluation.cwe.replay import engine_digest

    registration = manifest()
    start_engine = engine_digest()
    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
    _save(out, "manifest", registration)
    q, _ = freeze()
    start = perf_counter_ns()
    hits = collect(population(q))
    timings = dict(transportNs=perf_counter_ns() - start)
    _save(out, "hits", hits)
    evidence = {}
    for reverse, first, again in ((False, "first", "repeat"), (True, "reverse", "reverse-repeat")):
        batch, repeats, timings[first] = _measure(q, reverse, mode)
        for key, value in ((first, batch), (again, repeats)):
            _save(out, key, value)
            evidence[key] = value
    stability = _stability(evidence)
    _save(out, "stability", stability)
    start = perf_counter_ns()
    additions, report = tally(evidence["first"], hits)
    require(
        encoded((additions, report)) == encoded(tally(evidence["reverse"], hits)) or stability["reversed"],
        "different replay scores",
    )
    timings["scoreNs"] = perf_counter_ns() - start
    require(start_engine == engine_digest(), "engine change during run")
    result = dict(
        engine=start_engine,
        mode=mode,
        manifest=registration,
        stability=stability,
        report=report,
        additions=[] if any(stability.values()) else additions,
    )
    _save(out, "report", result)
    _save(out, "timings", timings)
    return dict(result, first=evidence["first"], hits=hits)


def verify(folder):
    def read(key):
        return json.loads((Path(folder) / (key + ".json")).read_bytes())

    report, hits = read("report"), read("hits")
    data = {key: read(key) for key in ("first", "repeat", "reverse", "reverse-repeat")}
    stability = _stability(data)
    require(
        not any(stability.values()) and read("stability") == report["stability"] == stability,
        "unstable answers",
    )
    require(
        encoded(read("manifest")) == encoded(manifest()) == encoded(report["manifest"]), "changed panel"
    )
    for replies in data.values():
        require(
            encoded(tally(replies, hits)) == encoded([report["additions"], report["report"]]),
            "different grades",
        )
    return dict(
        engine=report["engine"],
        mode=report["mode"],
        report=digest(report),
        first=digest(data["first"]),
        hits=digest(hits),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--mode", choices=("public", "typed"), default="public")
    args = parser.parse_args()
    if args.action == "freeze":
        result = lock(args.directory)
    elif args.action == "verify":
        result = verify(args.directory)
    else:
        data = run(args.directory, mode=args.mode)
        result = dict(
            engine=data["engine"],
            grades=data["report"]["grades"],
            pairs=len(data["additions"]),
            stability=data["stability"],
            transport=data["report"]["transport"]["totals"],
        )
    print(encoded(result).decode().strip())


if __name__ == "__main__":
    main()
