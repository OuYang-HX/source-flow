"""Check directional width contracts and explicit text lengths at fixed sites."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import advanced_evidence, contextual_evidence as prior, evidence, extension_oracle, lexical
from .replay import _check, _json

CONTRACTS = {
    135: "documented-multibyte-length-different-count",
    192: "zero-extension-when-format-requires-sign-bits",
    194: "sign-extension-when-format-requires-zero-bits",
}


def _lengths(rows, counts, excluded):
    for n, (case, item) in enumerate(zip(lexical.units.fixtures(), rows, strict=True)):
        result = item["response"]
        grade = lexical.units._score(case, result)
        _check(item["index"] == n and item["group"] == case["group"]
               and item["outcome"] == grade and grade in {"matched", "guarded", "unresolved"},
               "changed text position, label or prediction")
        if case["group"] != "documents":
            excluded["text/"+case["group"]] += 1
            continue
        expected = case["expected"]["comparison"]["status"] == "different-count"
        actual = None
        if result["complete"]:
            operation = result["comparison"]
            _check(operation["unit"] == case["document"], "unrelated text requirement")
            actual = result["count"] != operation["count"]
            _check(actual == (operation["status"] == "different-count"), "inconsistent unit arithmetic")
        prior._record(counts, 135, case["file"], expected, actual)


def _effect(answer, required):
    if not answer["complete"]:
        return None
    mode, top = answer["extension"], answer.get("sourceHighBit")
    _check(mode in {"sign", "zero"} and required in ("sign", "zero")
           and top in {"all", "none", "some"}, "invalid bit rule")
    _check(answer["highOnes"] == (top if mode == "sign" else "none"),
           "inconsistent high-bit observations")
    if mode == required:
        return "same-mode"
    return {"all": "all-different", "none": "same-bits", "some": "some-different"}[top]


def _widths(packet, counts, excluded):
    scored = extension_oracle.score(packet)
    for case, item in zip(extension_oracle._verified(), scored["records"], strict=True):
        _check(item["status"] in {"exact", "abstained", "unknown"} and item["key"] == case.key,
               "invalid selection or widening answer")
        if not case.expected:
            excluded["widening/guard"] += 1
            continue
        # One actual rule, two externally supplied formats. Keep the matching
        # rule as a separate control. Never assign a position to both CWEs.
        for label in case.contracts:
            actual = _effect(item["response"], label["required"])
            expected = label["effect"]
            _check(actual in {None, expected}, "extension output disagrees with independent bit witnesses")
            if expected in {"same-mode", "some-different"}:
                excluded["contract/"+expected] += 1
                continue
            _check(expected in {"same-bits", "all-different"}, "unrecognized extension effect")
            code = 194 if label["required"] == "zero" else 192
            prior._record(counts, code, case.file, expected == "all-different",
                          actual == "all-different" if actual is not None else None)


def extend(folder):
    summary = json.loads((folder/"summary.json").read_bytes())
    _check(summary["lock"] == lexical.LOCK and lexical.units.freeze()["inputsSha256"] == lexical.TEXT,
           "unexpected lexical protocol")
    def read(name):
        return json.loads(evidence._file(folder, summary, name+".json"))
    counts, excluded = defaultdict(Counter), Counter()
    _lengths(read("units"), counts, excluded)
    _widths(read("extensions"), counts, excluded)
    rows, details = [], {}
    for (code, lang), stats in sorted(counts.items()):
        details.setdefault(code, {})[lang] = stats
        if stats["correctPositive"] and stats["correctNegative"]:
            rows.append(dict(cwe=code, language=lang, contract=CONTRACTS[code],
                             **{k: stats[k] for k in ("positive", "negative", "positiveMissed",
                                                       "negativeRetained", "unknown")}))
    return rows, dict(stats=details, excluded=excluded)


def project(first, advanced, contextual, current):
    summaries = [json.loads((p/"summary.json").read_bytes()) for p in (first, advanced, contextual, current)]
    _check(len({m["engineSha256"] for m in summaries}) == 1, "proofs require the same engine")
    before, previous = prior.project(first, advanced, contextual)
    extra, details = extend(current)
    combined = sorted(before + extra, key=lambda row: (row["cwe"], row["language"]))
    return combined, dict(coverage=evidence.coverage(combined), previous=previous["coverage"],
                          additionalCells=len(extra), **details)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "advanced", "contextual", "current"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows, profile = project(args.first, args.advanced, args.contextual, args.current)
    advanced_evidence.save(rows, args.out)
    print(_json(profile).decode().strip())
