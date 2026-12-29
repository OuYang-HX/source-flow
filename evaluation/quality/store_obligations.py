"""Compare local read obligations against unchanged SARD #111 write candidates."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from jstring import Inspector

from evaluation.cwe import store_trial as base
from evaluation.cwe.compare import _check
from evaluation.cwe.suite import open_suite
from evaluation.cwe.syntax_trial import _grade, _scan, _summary

RULE_DIGEST = "9f73813e91b4675649c97dc5fc9d0e79c497b45b3885b88d2c2c2ded578f8863"
CONTROL_LEDGER = "62e53e6e3b639151777b27ac17b18e06422ff0b78e70d0b2106eed96abda86dc"


def _status(action, selected, offset):
    # Retain the original local-variable and same-position requirements.
    if action != "possibleRead":
        return "ineligible"
    ids = selected.get("selectedDefinitions")
    defs = selected.get("definitions")
    if (selected.get("complete") is not True or not isinstance(ids, list) or len(ids) != 1
            or type(ids[0]) is not int or not isinstance(defs, list) or len(defs) != 1):
        return "unknown"
    row = defs[0]
    if (not isinstance(row, dict) or type(row.get("id")) is not int or row.get("id") != ids[0]
            or row.get("kind") != "assignment" or row.get("byteOffset") != offset
            or row.get("status") != selected.get("status")):
        return "unknown"
    status = row.get("status")
    uses = row.get("firstUses")
    if status == "must" and (not isinstance(uses, list) or not uses or selected.get("reasons") != []
                             or row.get("reasons") != [] or row.get("stops") != []
                             or any(type(i) is not int or i < 0 for i in uses)):
        return "unknown"
    return status if status in ("must", "may", "never") else "unknown"


def _predict(raw, original):
    if not original:
        return []
    sites = [(r[0], r[1]) for r in original]
    view = Inspector({"F.java": raw})
    answers = view.at_many("F.java", sites, facts="obligations")
    rows = []
    for row, answer in zip(original, answers, strict=True):
        lo, hi, tag, action, _, _ = row
        offset = {"start": lo, "end": hi}
        _check(answer.get("byteOffset") == offset, "obligation offset changed")
        status = _status(action, answer["facts"]["obligations"], offset)
        rows.append((lo, hi, tag, status))
    return rows


def _score(selected, roots, outputs):
    totals = Counter()
    by_status = Counter()
    lost = []
    digest = sha256()
    for case, files in selected:
        original, retained = [], []
        for name in files:
            sites = outputs[name]
            original.append([r[:3] for r in sites])
            retained.append([r[:3] for r in sites if r[3] != "must"])
            by_status.update(r[3] for r in sites)
        trees = tuple(roots[name] for name in files)
        _, prior = _grade(case, trees, original, base.TAGS)
        counts, current = _grade(case, trees, retained, base.TAGS)
        if counts["pairedCases"] and prior["bad"] and not current["bad"]:
            lost.append(case.number)
        totals.update(counts)
        digest.update((json.dumps([case.number, [outputs[n] for n in files], current], sort_keys=True)
                       + "\n").encode())
    summary = dict(_summary(totals), reviews=totals["badHit"] + totals["goodHit"],
                   badMiss=totals["bad"] - totals["badHit"])
    return dict(obligations=summary, byStatus=dict(by_status), lostPositiveCases=lost,
                ledgerSha256=digest.hexdigest())


def run(path, executable):
    _check(sha256(base.RULES).hexdigest() == RULE_DIGEST, "write rules changed")
    with open_suite(path) as (archive, cases, meta):
        selected = [(case, [f"F{case.number:05d}_{i}.java" for i in range(len(case.files))])
                    for case in cases if case.cwe == 563]
        sources = {name: archive.read(member.path) for case, files in selected
                   for name, member in zip(files, case.files, strict=True)}
    version, roots, hits = _scan(executable, sources, base.RULES, base.TAGS)
    control = {name: base._predict(raw, hits[name]) for name, raw in sources.items()}
    historical = base._score(selected, roots, control)
    _check(historical["ledgerSha256"] == CONTROL_LEDGER, "scanner positions or baseline decisions changed")
    predictions = {name: _predict(raw, control[name]) for name, raw in sources.items()}
    comparison = _score(selected, roots, predictions)
    totals = historical["overall"]
    first, last = totals["syntax"], comparison["obligations"]
    for key in ("cases", "files", "bad", "good", "pairedCases", "unpairedCases"):
        _check(first[key] == last[key], "population changed")
    _check(sum(comparison["byStatus"].values()) == first["sites"], "missing sites")
    _check(first["badHit"] - last["badHit"] == len(comparison["lostPositiveCases"]), "loss mismatch")
    return dict(schema=1, population="SARD #111 Java local writes", dataset=meta, astGrep=version,
                ruleSha256=RULE_DIGEST, baselineLedger=CONTROL_LEDGER,
                syntax=first, possibleRead=totals["combined"], directEvidence=totals["evidenceOnly"],
                delta=dict(fewerReviews=first["reviews"] - last["reviews"],
                           fewerNegativeReviews=first["goodHit"] - last["goodHit"],
                           lostPositives=first["badHit"] - last["badHit"]), **comparison)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    if not (archive := os.environ.get("JULIET_JAVA_ZIP")):
        cli.error("set JULIET_JAVA_ZIP")
    try:
        report = run(Path(archive), os.environ.get("AST_GREP", "ast-grep"))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(report["delta"], sort_keys=True))


if __name__ == "__main__":
    main()
