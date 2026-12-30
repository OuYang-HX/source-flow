"""Paired offline #111 replay using the same six classroom grading rules.

Only the two requested solver keys differ. No protocol or label enters
their computation. A failed retention check is a result to preserve.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

from jstring import Inspector
from evaluation.cwe import juliet, measure, probe, replay
from .replay import _check, _json

BASE = "a5a4da34c45a889f2992e81c7622b18037994e2ebcfa1cf44c5e583b2209460c"
FROZEN = dict(schema=1, files=46177, captures=590494, primitiveFields=True,
              inputSha256="f7405c4d74ecba4fece99f06dbe51ea5104fc02bd32a3b1794be2193a4be830e",
              protocolSha256=replay.PROTOCOL)


class _IntegerInspector(Inspector):
    """Use the normal batching, value fallback, caching, and observation code."""
    def _extended(self, key, file, node, unit):
        if key in ("state", "constraints"):
            key = "integer_"+key
        return super()._extended(key, file, node, unit)


def _record(folder, tag):
    return json.loads((folder/(tag+".json")).read_bytes())


def run(juliet_zip, ast_grep, out):
    from hashlib import file_digest
    with juliet_zip.open("rb") as f:
        _check(file_digest(f, "sha256").hexdigest() == juliet.SHA256, "expected Java suite #111")
    with patch.object(probe, "Inspector", _IntegerInspector):
        receipt = replay.run(juliet_zip, ast_grep, out)
    _check(receipt == dict(FROZEN, engineSha256=replay.engine_digest(), ledgerSha256=receipt["ledgerSha256"]),
           "different scanner input or source")
    return receipt


def _rows(folder, trace, report):
    digest, rows = sha256(), []
    with (folder/"cases.jsonl").open("rb") as f:
        for number, line in enumerate(f, 1):
            digest.update(line)
            row = json.loads(line)
            _check(row["number"] == number and row["counts"]["cases"] == 1, "non-contiguous ledger")
            expected = set(measure.PROFILES) if row["cwe"] in measure.MODELED else set()
            _check(row["profiles"].keys() == expected, "different category eligibility")
            rows.append(row)
    _check(len(rows) == 28881 and digest.hexdigest() == trace["ledgerSha256"] == report["ledgerSha256"],
           "incomplete or changed ledger")
    _check(measure.totals(rows) == report["coverage"] and all(
        measure.summarize(rows, p) == report["profiles"][p] for p in measure.PROFILES),
        "unreproducible scoring")
    return rows


def _transitions(old, new, profile):
    nonempty = 0
    by_class = defaultdict(Counter)
    changed = []
    for a, b in zip(old, new, strict=True):
        _check(all(a[k] == b[k] for k in ("number", "cwe", "family", "variant")), "different sample")
        for suffix in ("Sites", "Overlap", "Unassigned"):
            key = profile+suffix
            _check(a["counts"].get(key, 0) == b["counts"].get(key, 0), "changed observations")
        if profile not in a["profiles"]:
            continue
        x, y = (row["profiles"][profile]["scenarios"] for row in (a, b))
        _check(x.keys() == y.keys(), "scenario labels changed")
        for label in sorted(x):
            raw, prev, before = x[label]
            count, used, after = y[label]
            _check(count == raw and 0 <= before <= prev <= raw and 0 <= after <= used <= raw,
                   "different raw sites or invalid retained count")
            nonempty += int(bool(raw))
            target = "positive" if label == "bad" else "negative"
            status = ("removed" if prev and not used else "added" if used and not prev
                      else "retained" if used else "absent")
            by_class[str(a["cwe"])][target+"/"+status] += 1
            if x[label] != y[label]:
                changed.append([a["number"], a["cwe"], label, raw, prev, used, before, after])
    total = sum(by_class.values(), Counter())
    return dict(byCwe=by_class, total=total, initial=nonempty, changes=changed)


def compare(base, candidate):
    control, treatment = [_record(folder, "trace") for folder in (base, candidate)]
    _check(control == dict(FROZEN, engineSha256=treatment["engineSha256"], ledgerSha256=BASE)
           and treatment == dict(control, ledgerSha256=treatment["ledgerSha256"]),
           "expected paired engine and identical raw captures")
    a, b = [_record(folder, "report") for folder in (base, candidate)]
    _check(all(a[k] == b[k] for k in ("engine", "schema", "modeled", "batchSize", "dataset", "ruleSha256"))
           and b["ruleSha256"] == replay.RULES and b["dataset"]["archive_sha256"] == juliet.SHA256,
           "changed protocol or input")
    old, new = _rows(base, control, a), _rows(candidate, treatment, b)
    result = {}
    for p in measure.PROFILES:
        pairs = _transitions(old, new, p)
        left, right = a["profiles"][p], b["profiles"][p]
        _check(left["overall"]["baseline"] == right["overall"]["baseline"], "changed baseline")
        total = pairs["total"]
        for key, sign in (("tp", "positive"), ("fp", "negative")):
            _check(left["overall"]["combined"][key] == total[sign+"/retained"] + total[sign+"/removed"]
                   and right["overall"]["combined"][key] == total[sign+"/retained"] + total[sign+"/added"],
                   "transition count mismatch")
        _check(not left["lost"] and total["positive/removed"] == len(right["lost"]), "positive retention mismatch")
        agg = [r["coverage"]["total"] for r in (a, b)]
        result[p] = dict(pairs, before=left["overall"], after=right["overall"], lost=right["lost"],
                         lostOverlapLines=[s[p+"LostOverlapLines"] for s in agg],
                         direct=[r["pointOnly"]["combined"] for r in (left, right)],
                         layout=[r["byLayout"] for r in (left, right)],
                         actions=[r["actions"] for r in (left, right)],
                         classes=[r["byCwe"] for r in (left, right)])
    aux = [{k: n for k, n in report["coverage"]["total"].items() if
            k.startswith(("allFixed", "fixed", "withArguments", "arguments", "casesWith"))} for report in (a, b)]
    return dict(engineSha256=treatment["engineSha256"], standard=control, candidate=treatment, profiles=result,
                columns=["case", "cwe", "scenario", "raw", "standard", "candidate", "pointOld", "pointNew"],
                fixedArgumentDiagnostics=aux)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--juliet", type=Path, required=True)
    cli.add_argument("--ast-grep", default=os.environ.get("AST_GREP", "ast-grep"))
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--base", type=Path)
    args = cli.parse_args()
    print(_json(run(args.juliet, args.ast_grep, args.out)).decode().strip())
    if args.base:
        result = compare(args.base, args.out)
        (args.out/"paired.json").write_bytes(_json(result))
        for name, panel in result["profiles"].items():
            print(name, panel["total"], panel["lostOverlapLines"])
