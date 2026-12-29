"""Paired public-API residual-use trials, graded by the original two scorers."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from . import repeated_guards, uses

_LOCKS = {
    "basic": ("1a5982ec87330d76b58dff4dc4b4383ba12e69cc7c64a97daa2d9cfa7999f487",
              "b7f6a6a7563e18a1ab3fa1e1dac62cbefd96dfb80bce7e184b6a63fb29c809d1"),
    "independent": ("91afe1a7b3f99fa627d504cfa58f12b289269143b50d59c311aa1221a33439d1",
                    "76ad59871fb10378ebc658d927cec6c40a2bb3afb1967c30b9614bd8f32989db"),
}
_BASE = {
    "basic": "173ba2ddff9798b4d54c1bd31c5e0256581bf5a4ee61ec68ccfeb785d9b46c7f",
    "independent": "727d7f7756f894f7f73ab19e783cbfe6c4f7fcbd19f7f25aa4864948aaedfde2",
}
_FACTS = ("uses", "use_paths")


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _span(name, item):
    if name == "basic":
        return "Layout.java", (item["write"], item["write"] + 1)
    return item["file"], item["selected"]


def _query(item, name, fact):
    from jstring import Inspector
    file, span = _span(name, item)
    start = perf_counter_ns()
    view = Inspector({file: item["source"]})
    data = view.at(file, *span, facts=fact)
    middle = perf_counter_ns()
    again = view.at(file, *span, facts=fact)
    end = perf_counter_ns()
    if data != again or data["byteOffset"] != dict(zip(("start", "end"), span, strict=True)):
        raise ValueError("unstable or misplaced response")
    return data["facts"][fact], middle - start, end - middle


def _score(item, name, fact):
    from jstring import Inspector
    from jstring.structure import enclosing
    file, span = _span(name, item)
    view = Inspector({file: item["source"]})
    node = view.evaluator.exact_node(file, *span)
    unit = view._unit(enclosing(node), "java")
    if name == "basic":
        return uses._check(file, item, fact, unit) or uses._interpret(item, fact), None
    observed = repeated_guards._project(item, unit, node, fact)
    decision, proof, _ = repeated_guards._score(item, fact["status"], observed)
    return decision, proof


def compare(before, after):
    failed, gains, losses = [], [], []
    correct = {"proved", "provedMust", "provedNever"}
    accepted = correct | {"mixed", "guarded", "unresolved", "unresolvedMust", "unresolvedNever",
                          "mixedOpen", "mixedOpaque"}
    for i, ((x, ex), (y, ey)) in enumerate(zip(before, after, strict=True)):
        if x not in accepted or y not in accepted or "missing" in (ex, ey):
            failed.append(i)
        if x in correct and y != x or ex == "exact" and ey != ex or x in ("mixed", "guarded") and y != x:
            losses.append(i)
        if x not in correct and y in correct:
            gains.append(i)
    return dict(failures=failed, gained=gains, losses=losses)


def run(out, *, reverse=False):
    out.mkdir(parents=True, exist_ok=True)
    results, elapsed = {}, {}
    for name, source in (("basic", uses), ("independent", repeated_guards)):
        protocol = source.freeze()
        if (protocol["inputsSha256"], protocol["scorerSha256"]) != _LOCKS[name]:
            raise ValueError("unrecognized use protocol")
        questions = list(source.fixtures())
        raw = {fact: [] for fact in _FACTS}
        times = {fact: Counter() for fact in _FACTS}
        for i, case in enumerate(questions):
            for key in (_FACTS[::-1] if (i + reverse) % 2 else _FACTS):
                try:
                    data, first, warm = _query(case, name, key)
                    times[key].update(firstNs=first, warmNs=warm)
                except Exception as exc:
                    data = dict(error=type(exc).__name__)
                raw[key].append(data)
        elapsed[name] = times
        scores, summary = {}, {"protocol": protocol}
        for key in _FACTS:
            buf = encode(raw[key])
            (out / f"{name}-{key}.json").write_bytes(buf)
            digest = sha256(buf).hexdigest()
            if key == "uses" and digest != _BASE[name]:
                raise ValueError("changed public baseline")
            entries = []
            for item, answer in zip(questions, raw[key], strict=True):
                try:
                    entries.append(_score(item, name, answer))
                except Exception as exc:
                    entries.append((type(exc).__name__, "invalid"))
            scores[key] = entries
            summary[key] = dict(sha256=digest, bytes=len(buf), decisions=Counter(x for x, _ in entries),
                                evidence=Counter(y for _, y in entries if y))
        results[name] = dict(summary, delta=compare(*(scores[k] for k in _FACTS)))
        (out / f"{name}-grades.json").write_bytes(encode(scores))
    return results, elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    summary, timing = run(args.out)
    (args.out / "timing.json").write_bytes(encode(timing))
    (args.out / "results.json").write_bytes(encode(summary))
    print(json.dumps(summary, sort_keys=True))
    if any(r["delta"]["failures"] or r["delta"]["losses"] for r in summary.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
