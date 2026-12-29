"""Verify one or more paired Juliet Java 1.3 result directories offline."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import juliet, suite
from .experiment import RULES
from .full import coverage_csv
from .measure import MODELED, PROFILES, summarize, totals
from .probe import rule_text


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _counts(counts):
    return all(type(v) is int and v >= 0 for v in counts.values())


def _reports(root):
    report, pr = (json.loads((root / name).read_bytes()) for name in ("report.json", "pr.json"))
    dataset = dict(suite._EXPECTED, archive_sha256=juliet.SHA256, out_of_range_flaws=[])
    for doc, rules in ((report, rule_text()), (pr, (RULES / "methods.yml").read_text("utf-8"))):
        _check(doc["schema"] == 1 and doc["dataset"] == dataset, "unexpected schema or dataset")
        _check(doc["ruleSha256"] == sha256(rules.encode()).hexdigest(), "ruleSha256 mismatch")
        _check(re.fullmatch("[0-9a-f]{64}", doc["ledgerSha256"]), "invalid ledgerSha256")
        doc.pop("seconds")
    _check(report["modeled"] == sorted(MODELED), "unexpected modeled categories")
    engine = report["engine"]
    for key in ("sourceFlow", "astGrep", "java", "treeSitter"):
        _check(isinstance(engine[key], str) and engine[key], f"missing engine {key}")
    _check(pr["engine"] == {k: engine[k] for k in ("sourceFlow", "astGrep")} | {"facts": "symbols"},
           "PR engine mismatch")
    # Input directory paths are never included in the comparison.
    engine.pop("os")
    engine.pop("arch")
    _check(re.fullmatch(r"\d+\.\d+\.\d+", engine["python"]), "invalid Python version")
    engine["python"] = engine["python"].rsplit(".", 1)[0]
    for p in PROFILES:
        result = report["profiles"][p]
        _check(not result["lost"] and result["overall"]["delta"]["lostPositives"] == 0,
               f"{p} lostPositives")
        _check(report["coverage"]["total"][p + "LostOverlapLines"] == 0, f"{p} lostOverlapLines")
    _check(pr["overall"]["missedEdits"] == 0, "PR missedEdits")
    return report, pr


def _pr_counts(pr, coverage, rows):
    # The PR producer publishes only the digest of its trace. Its digest can
    # be compared across runs, while its aggregate counts can be checked here.
    missing = pr["noCandidateCaseNumbers"]
    _check(all(type(n) is int and 1 <= n <= len(rows) for n in missing)
           and missing == sorted(set(missing)), "invalid PR case numbers")
    skipped = Counter(str(rows[n - 1]["cwe"]) for n in missing)
    _check(pr["byCwe"].keys() == coverage["byCwe"].keys(), "incomplete PR byCwe")
    total = Counter()
    for cwe, group in pr["byCwe"].items():
        total.update(group)
        count = Counter(group)
        _check(not count["missedEdits"], f"PR missedEdits in CWE {cwe}")
        _check(_counts(group) and group["cases"] == coverage["byCwe"][cwe]["cases"]
               and group["noCandidateCases"] == skipped[cwe]
               and count["editedCases"] + skipped[cwe] == group["cases"]
               and count["editedCases"] + count["extraKept"] == count["needsReview"]
               and count["needsReview"] <= count["candidates"], f"invalid PR counts in CWE {cwe}")
    _check(_counts(pr["overall"]) and dict(total) == pr["overall"]
           and total["editedCases"] + len(missing) == len(rows), "PR overall or editedCases mismatch")


def _rebuild(stream, report, pr):
    rows = []
    for number, line in enumerate(stream, 1):
        row = json.loads(line)
        counts = row["counts"]
        _check(type(row["number"]) is int and row["number"] == number, f"case order at {number}")
        _check(type(row["cwe"]) is int and row["cwe"] > 0 and _counts(counts)
               and counts["cases"] == 1 and counts["files"] > 0
               and re.fullmatch("[0-9a-f]{64}", row["siteSha256"]), f"invalid case {number}")
        profiles = row["profiles"]
        _check(set(profiles) == (set(PROFILES) if row["cwe"] in MODELED else set()),
               f"profile coverage at case {number}")
        for p, data in profiles.items():
            scenarios = data["scenarios"]
            positive = int("bad" in scenarios)
            _check(scenarios.keys() == profiles[PROFILES[0]]["scenarios"].keys()
                   and positive == counts.get("scenariosPositive", 0)
                   and len(scenarios) - positive == counts.get("scenariosNegative", 0),
                   f"scenario coverage at case {number}")
            _check(not counts[p + "LostOverlapLines"] and counts[p + "Overlap"] == counts[p + "RetainedOverlap"],
                   f"{p} lostOverlapLines at case {number}")
        rows.append(row)
    coverage = totals(rows)
    meta = report["dataset"]
    _check(len(rows) == meta["manifest_testcases"] and coverage["total"]["files"] == meta["java_files"]
           and len(coverage["byCwe"]) == meta["cwes"] and coverage == report["coverage"],
           "case coverage or byCwe mismatch")
    profiles = {p: summarize(rows, p) for p in PROFILES}
    for p, result in profiles.items():
        _check(not result["lost"], f"{p} lostPositives in cases.jsonl")
        _check(set(result["byCwe"]) == set(map(str, MODELED)), f"{p} missing modeled category")
    _check(profiles == report["profiles"], "scenario profile mismatch")
    _pr_counts(pr, coverage, rows)


def compare(*directories: Path) -> dict:
    """Replay the first ledger, then require identical ledger bytes and results."""
    _check(directories, "expected at least one result directory")
    reference = None
    with TemporaryDirectory() as tmp:
        csv = Path(tmp) / "coverage.csv"
        for index, root in enumerate(directories, 1):
            report, pr = _reports(root)
            with (root / "cases.jsonl").open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
                _check(digest == report["ledgerSha256"], f"cases.jsonl ledgerSha256 mismatch in run {index}")
                if reference is None:
                    stream.seek(0)
                    _rebuild(stream, report, pr)
                    coverage_csv(report, csv)
                    reference = report, pr
                else:
                    for name, doc, expected in zip(("report", "PR"), (report, pr), reference, strict=True):
                        _check(doc["ledgerSha256"] == expected["ledgerSha256"],
                               f"{name} ledgerSha256 differs in run {index}")
                        _check(doc == expected, f"{name} differs in run {index}")
            _check((root / "coverage.csv").read_text("utf-8") == csv.read_text("utf-8"),
                   f"coverage.csv mismatch in run {index}")
    return {"runs": len(directories), "cases": report["coverage"]["total"]["cases"],
            "files": report["coverage"]["total"]["files"], "cwes": len(report["coverage"]["byCwe"]),
            "editedCases": pr["overall"]["editedCases"], "ledgerSha256": report["ledgerSha256"],
            "prLedgerSha256": pr["ledgerSha256"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="+", type=Path, metavar="DIR")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(compare(*args.directories), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
