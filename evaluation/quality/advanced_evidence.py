"""Count narrow two-sided evidence, without changing the frozen catalog."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path

from . import advanced, architecture, arity, evidence, observations, operator_trial
from .replay import _check, _json

EXTENSIONS = {**evidence.LANG, "ts": "typescript", "tsx": "tsx", "ets": "arkts"}
DESIGN = {"layer-count": 1044, "dependencies": 1068, "manager": 1083, "resource-sites": 1084,
          "single-layer": 1092, "adapter-placement": 1100}


def _range_violation(data):
    count, low, high = (data[k] for k in ("arguments", "minArgs", "maxArgs"))
    _check(type(count) is int and type(low) is int and 0 <= low and 0 <= count and
           (high is None or type(high) is int and high >= low), "invalid count interval")
    return count < low or high is not None and count > high


def _syntax(folder, summary):
    """Recompute every label and action association from the locked ledger."""
    original = json.loads(evidence._file(folder, summary, "syntax/observations.json"))
    raw = evidence._file(folder, summary, "syntax/observations.jsonl")
    _check(sha256(raw).hexdigest() == original["decisionsSha256"] == operator_trial.LEDGER
           and original["packSha256"] == observations.PACK and original["inputs"] == observations.INPUTS,
           "reference observations changed")
    for ext, lang in observations.LANGUAGE.items():
        rules = evidence._file(folder, summary, f"syntax/{ext}.yml")
        _check(rules == observations.rules(lang), "selector file changed")
    all_cases = {f"X{i:05}.{c.ext}": c for i, c in enumerate(observations.cases())}
    totals = defaultdict(Counter)
    arities = {}
    for line in raw.splitlines():
        key, fact, digest, grade, captures, answers = json.loads(line)
        case = all_cases.pop(key)
        _check(fact == case.fact and digest == observations._digest([case.source, case.start, case.end]),
               "observation query changed")
        points = {(a, b): (action, conditional) for a, b, action, conditional in answers}
        _check(len(points) == len(answers) == sum(f == observations.FAMILIES[fact] for f, a, b in captures),
               "missing or repeated action")
        stats, result = observations._score(case, points)
        _check(list(result) == grade, "different grade")
        totals[fact, case.ext].update(stats)
        if fact == "arity":
            identity = arity._digest([case.file, case.source, case.start, case.end])
            _check(identity not in arities, "duplicate argument query")
            arities[identity] = result[1]
    _check(not all_cases and all(dict(counts) == original["byLanguage"][fact][ext]
                                 for (fact, ext), counts in totals.items()), "changed language totals")
    _check(original["totals"] == summary["syntax"]["totals"], "syntax summary changed")
    return totals, arities


def _arguments(folder, summary, positions):
    report = json.loads(evidence._file(folder, summary, "arity.json"))
    rows = list(arity.cases())
    _check(arity._digest(rows) == advanced.ORACLES["arity"] and report["oracleSha256"] == arity._digest(rows)
           and report["predictionSha256"] == arity._digest(report["answers"]), "changed argument ledger")
    totals = defaultdict(Counter)
    for query, response in zip(rows, report["answers"], strict=True):
        previous = positions.pop(arity._digest(query["query"]))
        truth = query["expected"]
        if truth is None:
            continue
        group = totals[query["language"]]
        flag = _range_violation(truth)
        observed = None if response is None else _range_violation(response)
        # An arity error is strictly about the permitted number. Keyword
        # binding errors in range remain negatives, including duplicates.
        coarse = previous in {"keep", "unknown"}
        retained = previous != "miss" and observed is not False
        group.update(positive=int(flag), negative=int(not flag), positiveMissed=int(flag and not retained),
                     negativeRetained=int(not flag and retained), unknown=int(observed is None),
                     broaderNegativeRetained=int(not flag and coarse))
    _check(not positions, "unmatched argument query")
    return totals


def extend(folder):
    summary = json.loads((folder / "summary.json").read_bytes())
    _check(summary["inputs"] == advanced.ORACLES and summary["controls"] == advanced._LOCK,
           "inconsistent advanced manifest")
    counts, positions = _syntax(folder, summary)
    rows = []

    def add(code, lang, contract, pos, neg, missed=0, extra=0, unknown=0):
        if not pos or not neg:
            return
        _check(all(type(n) is int and n >= 0 for n in (pos, neg, missed, extra, unknown)) and
               missed <= pos and extra <= neg and unknown <= pos + neg, "invalid observation")
        rows.append(dict(cwe=code, language=lang, contract=contract, positive=pos, negative=neg,
                         positiveMissed=missed, negativeRetained=extra, unknown=unknown))

    for (fact, ext), stats in counts.items():
        if fact in {"shifts", "loops"}:
            code, contract = ((1335, "shift-count-domain") if fact == "shifts" else
                              (835, "persistent-counted-loop"))
            add(code, EXTENSIONS[ext], contract, stats["positive"], stats["negative"],
                stats["syntaxMiss"] + stats["addedMiss"], stats["negativeReview"], stats["labelledUnknown"])
    comparisons = _arguments(folder, summary, positions)
    for lang, stats in comparisons.items():
        add(685, lang, "argument-count-out-of-range", stats["positive"], stats["negative"],
            stats["positiveMissed"], stats["negativeRetained"], stats["unknown"])

    report = json.loads(evidence._file(folder, summary, "architecture.json"))
    frozen = architecture.freeze()
    _check(all(report[k] == value for k, value in frozen.items()) and not report["failures"]
           and report["inputsSha256"] == advanced.ORACLES["architecture"]
           and report["matched"] == report["expected"], "incomplete design exercise")
    designs = defaultdict(Counter)
    for case in architecture.fixtures():
        if not case["complete"]:
            continue
        ext, = {Path(name).suffix[1:] for name in case["sources"]}
        designs[case["contract"]["kind"], EXTENSIONS[ext]][case["status"]] += 1
    for (kind, lang), stats in designs.items():
        add(DESIGN[kind], lang, "documented-" + kind, stats["deviation"], stats["conforms"])
    return sorted(rows, key=lambda r: (r["cwe"], r["language"])), comparisons


def project(previous, folder):
    prior = json.loads((previous / "summary.json").read_bytes())
    updated = json.loads((folder / "summary.json").read_bytes())
    _check(prior["engineSha256"] == updated["engineSha256"], "proofs require the same engine")
    old = evidence.project(previous)
    extra, counts = extend(folder)
    rows = sorted(old + extra, key=lambda r: (r["cwe"], r["language"]))
    report = dict(coverage=evidence.coverage(rows), previous=evidence.coverage(old),
                  argumentCounts=counts, additionalCells=len(extra))
    return rows, report


def save(rows, path):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=tuple(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("previous", type=Path, help="same-engine evaluation.quality.replay output")
    cli.add_argument("advanced", type=Path, help="same-engine evaluation.quality.advanced output")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows, report = project(args.previous, args.advanced)
    save(rows, args.out)
    print(_json(report).decode().strip())


if __name__ == "__main__":
    main()
