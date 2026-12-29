"""Narrow argument, iteration and precision contracts on exact classroom positions."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import advanced_evidence as advanced, arguments, contextual, evidence, iterations, precision_contract, promotions
from .replay import _check, _json

CONTRACTS = {195: "implicit-signed-to-unsigned-constant",
             686: "argument-type-mismatch", 687: "documented-integer-argument-range",
             834: "explicit-iteration-limit", 1339: "explicit-exact-fraction"}


def _record(counts, code, file, expected, observed, conditional=False):
    lang = advanced.EXTENSIONS[Path(file).suffix[1:]] if not file.endswith(".sql") else "sql"
    _check(type(expected) is bool and (observed is None or type(observed) is bool), "invalid outcome")
    target = counts[code, lang]
    keep = observed is not False or conditional
    target.update(positive=int(expected), negative=int(not expected),
                  positiveMissed=int(expected and not keep), negativeRetained=int(not expected and keep),
                  unknown=int(observed is None), conditional=int(conditional),
                  correctPositive=int(expected and observed is True),
                  correctNegative=int(not expected and observed is False),
                  wrong=int(observed is not None and expected is not observed))


def _arguments(rows, counts, guards):
    for case, item, grade in zip(arguments.fixtures(), rows["answers"], rows["outcomes"], strict=True):
        _check(grade == arguments._check(case, item), "changed argument association")
        _check(grade in {"guarded", "matched", "unresolved"}, "invalid argument evidence")
        if case["status"] == "unknown":
            _check(grade == "guarded", "unresolved contract was given a value")
            guards["arguments"] += 1
            continue
        code, positive = (687, "outside") if case["interval"] else (686, "incompatible")
        _record(counts, code, case["file"], case["status"] == positive,
                item["status"] == positive if item["complete"] else None)


def _promotions(rows, counts, guards):
    portable = [c for c in promotions.fixtures() if c["model"] is None]
    for case, response, grade in zip(portable, rows["answers"], rows["outcomes"], strict=True):
        _check(grade == promotions._score(case, response) and grade in {"matched", "guarded"},
               "inconsistent portable promotion answer")
        if grade == "guarded":
            guards["promotions"] += 1
            continue
        for expected, actual in zip(case["expected"]["operands"], response["operands"], strict=True):
            if (expected["constantPreserved"] is not None and expected["signednessChanged"]
                    and expected["convertedType"].startswith("unsigned ")):
                _check(type(actual["constantPreserved"]) is bool, "expected a constant operand result")
                _record(counts, 195, case["file"], not expected["constantPreserved"],
                        not actual["constantPreserved"])


def _iteration(rows, public, counts, guards):
    population = list(iterations.cases())
    _check(rows["oracleSha256"] == iterations._digest(population) == contextual.ORACLES["iterations"]
           and iterations._digest(rows["answers"]) == rows["predictionSha256"], "changed iteration inputs")
    for case, item, envelope in zip(population, rows["answers"], public, strict=True):
        file, _, start, end = case["query"]
        _check((envelope["file"], envelope["start"], envelope["end"]) == (file, start, end),
               "changed iteration position")
        proof = envelope["answer"]
        _check(contextual._public_projection("iterations", proof) == item["fact"],
               "changed public iteration answer")
        if proof["complete"]:
            selected, = (e for e in proof["evidence"] if e["role"] == "loop")
            _check(selected["byteOffset"] == dict(start=start, end=end), "misplaced iteration evidence")
        for (limit, label), actual in zip(case["budgets"], item["verdicts"], strict=True):
            fact = item["fact"]
            decision = ("unknown" if fact["status"] == "unknown" else "exceeded" if
                        fact["status"] == "persistent" or int(fact["count"]) > int(limit) else "within")
            _check(decision == actual, "changed iteration decision")
            if label == "unknown":
                _check(actual == "unknown", "unresolved loop has a budget verdict")
                guards["budgets"] += 1
                continue
            _record(counts, 834, case["query"][0], label == "exceeded",
                    None if actual == "unknown" else actual == "exceeded", bool(proof.get("assumptions")))


def _precision(rows, counts):
    for (query, expected), item in zip(precision_contract.cases(), rows, strict=True):
        _check(_json(item["expected"]) == _json(expected) and
               [item["file"], item["start"], item["end"]] == [query[0], query[2], query[3]],
               "changed precision label or position")
        value = item["prediction"]
        if value is None:
            observed = None
            grade = "unknown"
        else:
            _check(value["kind"] == "decimal" and value["format"] == expected["format"]
                   and type(value["exact"]) is bool, "invalid precision response")
            observed = not value["exact"]
            grade = "correct" if value["exact"] == expected["exact"] else "wrong"
        _check(item["outcome"] == grade, "changed precision grade")
        _record(counts, 1339, query[0], not expected["exact"], observed)


def extend(folder):
    summary = json.loads((folder / "summary.json").read_bytes())
    contextual._validate()
    _check(summary["inputs"] == contextual.ORACLES and summary["controls"] == contextual.LOCK,
           "inconsistent contextual manifest")

    def read(name):
        return json.loads(evidence._file(folder, summary, f"{name}.json"))

    guards, counts = Counter(), defaultdict(Counter)
    _arguments(read("arguments-public"), counts, guards)
    _promotions(read("promotions-public"), counts, guards)
    _iteration(read("iterations"), read("iterations-public"), counts, guards)
    _precision(read("coordinates"), counts)
    rows, details = [], {}
    for (code, lang), stats in sorted(counts.items()):
        details.setdefault(code, {})[lang] = stats
        if stats["correctPositive"] and stats["correctNegative"]:
            rows.append(dict(cwe=code, language=lang, contract=CONTRACTS[code],
                             **{k: stats[k] for k in ("positive", "negative", "positiveMissed",
                                                       "negativeRetained", "unknown")}))
    return rows, dict(stats=details, controls=guards)


def project(previous, extended, folder):
    summaries = [json.loads((p / "summary.json").read_bytes()) for p in (previous, extended, folder)]
    _check(len({m["engineSha256"] for m in summaries}) == 1, "proofs require the same engine")
    earlier, prior = advanced.project(previous, extended)
    extra, details = extend(folder)
    rows = sorted(earlier + extra, key=lambda r: (r["cwe"], r["language"]))
    return rows, dict(coverage=evidence.coverage(rows), previous=prior["coverage"],
                      additionalCells=len(extra), **details)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "advanced", "contextual"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows, report = project(args.previous, args.advanced, args.contextual)
    advanced.save(rows, args.out)
    print(_json(report).decode().strip())


if __name__ == "__main__":
    main()
