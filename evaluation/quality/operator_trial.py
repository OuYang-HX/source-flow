"""Paired, position-preserving operator checks on the frozen observations ledger."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from . import observations as original
from .replay import _check, _json

LEDGER = "c0fedc944b405dbb52041e4d42505fb3f788075fc45d276b79b1986a76c22647"
FAMILIES = ("shifts", "quotients")


def _population(folder):
    raw = (folder / "observations.jsonl").read_bytes()
    report = json.loads((folder / "observations.json").read_bytes())
    _check(sha256(raw).hexdigest() == report["decisionsSha256"] == LEDGER, "different reference decisions")
    _check(report["packSha256"] == original.PACK and report["inputs"] == original.INPUTS,
           "different selector or inputs")
    for ext, lang in original.LANGUAGE.items():
        _check((folder / (ext + ".yml")).read_bytes() == original.rules(lang), "different selector file")
    cases = {f"X{i:05}.{c.ext}": c for i, c in enumerate(original.cases())}
    for line in raw.splitlines():
        key, fact, digest, grade, captures, reference = json.loads(line)
        c = cases.pop(key)
        _check(c.fact == fact and digest == original._digest([c.source, c.start, c.end]), "different case")
        if fact not in FAMILIES:
            continue
        spans = [(a, b) for family, a, b in captures if family == "binary"]
        _check(spans == [(a, b) for a, b, _, _ in reference], "changed reference order")
        yield key, c, spans, grade, reference
    _check(not cases, "incomplete original population")


def _ask(c, positions, check, times):
    def ask():
        if check:
            return view.screen_operators(c.file, positions, fact=c.fact)
        return view.at_many(c.file, positions, facts=c.fact)

    start = perf_counter_ns()
    view = Inspector({c.file: c.source})
    first = ask()
    middle = perf_counter_ns()
    repeat = ask()
    end = perf_counter_ns()
    _check(first == repeat, "unstable operator answer")
    times["firstNs"] += middle - start
    times["repeatNs"] += end - middle
    return first


def _score(c, spans, grade, reference, plain, checked):
    totals = Counter()
    other = Counter()
    claims = {}
    details = []
    for span, prior, a, b in zip(spans, reference, plain, checked, strict=True):
        _check(a["byteOffset"] == b["byteOffset"] == dict(start=span[0], end=span[1]), "moved candidate")
        item = a["facts"][c.fact]
        previous = (original.action(c.fact, item), bool(item.get("assumptions")))
        claims[span] = previous
        _check(tuple(prior[2:]) == previous, "reference action changed")
        info = b["applicability"]
        scoped = span[0] == c.start and span[1] == c.end
        status = info["status"]
        totals["positions"] += 1
        totals[status] += 1
        review = previous[0] != "remove"
        group = "selected" if scoped else "other"
        totals[group] += 1
        totals[group + "Before"] += int(review)
        totals[group + "After"] += int(review and status != "other-operator")
        if status == "other-operator":
            _check(b["facts"] == {}, "unexpected analysis on out-of-scope operator")
            other[info["operator"]] += 1
            if scoped:
                label = original.classify(c.fact, c.expected)
                totals["positiveLost" if label is True else "negativeSkipped" if label is False
                       else "ungradedSkipped"] += 1
        else:
            _check(status in {"unknown", "applicable"} and a == {k: v for k, v in b.items()
                                                                if k != "applicability"},
                   "operator routing changed source facts")
        details.append([*span, scoped, status, info.get("operator"), previous[0]])
    _, current = original._score(c, claims)
    _check(tuple(grade) == current, "reference grade changed")
    return totals, other, details


def run(folder, *, reverse=False):
    times = defaultdict(Counter)
    counts, histogram = defaultdict(Counter), defaultdict(Counter)
    results = []
    for i, (key, case, positions, grade, reference) in enumerate(_population(folder)):
        # Alternate order and use independent inspectors for the two paths.
        first = bool(i % 2) ^ reverse
        values = {k: _ask(case, positions, k, times["screen" if k else "plain"]) for k in (first, not first)}
        sums, operators, details = _score(case, positions, grade, reference, values[False], values[True])
        counts[case.fact].update(sums)
        histogram[case.fact].update(operators)
        results.append([key, case.fact, details])
    return dict(schema=1, ledger=LEDGER, counts=counts, operators=histogram, rows=results), times


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("syntax", type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    report, timing = run(args.syntax, reverse=args.reverse)
    with args.out.open("xb") as output:
        output.write(_json(report))
    print(json.dumps(dict(counts=report["counts"], operators=report["operators"], times=timing), sort_keys=True))
