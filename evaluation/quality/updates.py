"""Independent replay of incremental editing, call dispatch and Boolean variants."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from evaluation.cwe.replay import engine_digest
from jstring import Inspector
from . import logic, scaling, syntax_comparison, update_costs
from .replay import _check, _json

HERE = Path(__file__).resolve().parent
ROOT = logic.ROOT.parent / "updates"
ENGINE = "14dcc122dabc7f1ff05e9b44728c96ed8d268ed9d3e20ca04220ec9b0db692eb"
FACTS = ("receiver_constraints", "correlated_constraints")
# The two registered standalone scripts expect neighboring absolute imports.
sys.path[:0] = [str(HERE), str(HERE / "boolean-variants/evaluation/quality")]
try:
    import dispatch_groups as dispatch
    import boolean_variants_capture as variant
finally:
    del sys.path[:2]


def _file(fact, suffix):
    digest = dispatch.BASE if fact == FACTS[0] else ENGINE
    return dispatch.ROOT / f"{fact}-{digest}.{suffix}.json"


def _observation(call):
    return {k: call[k] for k in ("id", "repeat", "answer")}


def variant_data():
    cases = scaling.read(variant.OUT / "cases.json")
    output = {}
    for key in ("forward", "reverse"):
        output[key] = list(map(variant.run, cases))
        cases.reverse()
    return output


def query_costs(pairs):
    panel = dispatch.cases()
    record = []
    saved = {fact: scaling.read(_file(fact, "raw")) for fact in FACTS}
    for pair in range(-1, pairs):
        direction = "reverse" if pair % 4 >= 2 else "forward"
        row = {}
        for fact in (FACTS if pair % 2 == 0 else FACTS[::-1]):
            calls = dispatch.collect(panel, Inspector, fact, direction == "reverse")
            for call, prior in zip(calls, saved[fact][direction], strict=True):
                _check(_observation(call) == _observation(prior), "dispatch reply changed")
            row[fact] = [[c["setupNs"], c["requestNs"]] for c in calls]
        if pair >= 0:
            record.append(dict(pair=pair, direction=direction, arms=row))
    return record


def _compare_dispatch(live):
    panel = dispatch.cases()
    data = (dispatch.ROOT / "panel.json").read_bytes()
    _check(data == dispatch.encode(panel) + b"\n", "dispatch registration")
    results = {}
    for fact in FACTS:
        raw = scaling.read(_file(fact, "raw"))
        _check(raw["fact"] == fact and raw["panel"] == sha256(data).hexdigest()
               and raw["engine"] == (dispatch.BASE if fact == FACTS[0] else ENGINE), "dispatch id")
        summary = dispatch.summarize(panel, raw)
        _check(scaling.read(_file(fact, "scores")) == summary, "dispatch scores")
        if live:
            for reverse, name in enumerate(("forward", "reverse")):
                repeat = dispatch.collect(panel, Inspector, fact, reverse)
                _check(list(map(_observation, repeat)) == list(map(_observation, raw[name])),
                       "dispatch replay " + fact + " " + name)
        results[fact] = summary["totals"]
    return results


def _variants(live):
    inputs = scaling.read(variant.OUT / "cases.json")
    raw = scaling.read(ROOT / "variants.json")
    if live:
        _check(variant_data() == raw, "variant capture")
    results = {}
    for direction in ("forward", "reverse"):
        old = scaling.read(variant.OUT / (direction + ".json"))
        counts = Counter()
        for item, before, value in zip(inputs, old, raw[direction], strict=True):
            _check(before["id"] == item["id"] and before["pass"] == variant.score(
                item, variant.normalize(item, before["raw"])), "original score")
            good = variant.score(item, variant.normalize(item, value))
            transition = ("kept" if good else "regressed") if before["pass"] else (
                "improved" if good else "unresolved")
            counts[item["file"] + "/" + transition] += 1
            counts["passed"] += good
            counts["before"] += before["pass"]
            counts["samples"] += 1
            counts["identical"] += value == before["raw"]
        results[direction] = dict(counts)
        inputs.reverse()
    results["orderChanges"] = sum(a != b for a, b in zip(
        raw["forward"], reversed(raw["reverse"]), strict=True))
    return results


def cost_summary(rows):
    _check(len(rows) == 24, "paired timing rounds")
    samples = {key: {"setup": [], "first": [], "repeat": []} for key in FACTS}
    for i, pair in enumerate(rows):
        _check(pair["pair"] == i and set(pair["arms"]) == set(FACTS)
               and pair["direction"] == ("reverse" if i % 4 >= 2 else "forward"), "pair order")
        for key, stamp in pair["arms"].items():
            _check(len(stamp) == 176, "cold and warm observations")
            for j, (init, query) in enumerate(stamp):
                _check(type(init) is int and (init == 0 if j % 2 else init > 0)
                       and type(query) is int and query > 0, "invalid timing")
            for k, total in (("setup", sum(x[0] for x in stamp)),
                             ("first", sum(x[1] for x in stamp[::2])),
                             ("repeat", sum(x[1] for x in stamp[1::2]))):
                samples[key][k].append(total)
    return {key: {k: {"medianMs": median(times) / 1e6,
                      "p95Ms": sorted(times)[22] / 1e6}
                  for k, times in groups.items()} for key, groups in samples.items()}


def _syntax(live):
    summary = update_costs.summarize(ROOT)
    if live:
        rows = (ROOT / "linux-a.jsonl").read_bytes().splitlines()
        options = {"incremental_syntax": True}
        answers = list(syntax_comparison.quality(Inspector, options))
        _check(answers == list(map(json.loads, rows[1:1 + len(answers)])) and len(answers) == 286,
               "editing observations")
        trace = (ROOT / "linux-a.trace.jsonl").read_bytes().splitlines()
        _check(list(syntax_comparison.trace(Inspector, options)) == list(map(json.loads, trace[1:])),
               "editing path")
    return summary


def verify(live=False):
    return dict(dispatch=_compare_dispatch(live), variants=_variants(live),
                costs=cost_summary(scaling.read(ROOT / "dispatch-times.json")), edits=_syntax(live))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture is not None:
        _check(engine_digest() == ENGINE, "capture requires original engine")
        args.capture.mkdir(parents=True, exist_ok=False)
        (args.capture / "variants.json").write_bytes(_json(variant_data()))
        (args.capture / "dispatch-times.json").write_bytes(_json(query_costs(24)))
        return
    obs = verify(args.live)
    _check(_json(obs) == (ROOT / "observations.json").read_bytes(), "update replay changed")
    print(json.dumps(dict(variants=obs["variants"]["forward"], costs=obs["costs"])))


if __name__ == "__main__":
    main()
