"""Offline integrity checks on miniature paired result directories."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.cwe import compare, full, juliet, measure, probe, suite


CWES = [*sorted(measure.MODELED), 999]


def record(number, cwe):
    counts = dict(cases=1, files=1, multiFile=0, annotatedCases=1,
                  scenariosPositive=1, scenariosNegative=1)
    profiles = {}
    if cwe in measure.MODELED:
        for p in measure.PROFILES:
            counts.update({p + "Overlap": 1, p + "RetainedOverlap": 1, p + "LostOverlapLines": 0})
            # The point-only counterfactual deliberately loses positives.
            profiles[p] = {"scenarios": {"bad": [2, 2, 0], "good1": [1, 0, 0]},
                           "actions": {"keep:multi-site": 2, "drop:example": 1}}
    return dict(number=number, cwe=cwe, family="tiny", variant="01", counts=counts,
                profiles=profiles, siteSha256="a" * 64)


def write(root, rows):
    ledger = b"".join(map(full._encode, rows))
    dataset = dict(suite._EXPECTED, archive_sha256=juliet.SHA256, out_of_range_flaws=[])
    engine = dict(sourceFlow="1.0", astGrep="ast-grep 1.0")
    common = dict(schema=1, dataset=dataset, batchSize=2)
    report = dict(**common, modeled=sorted(measure.MODELED), coverage=measure.totals(rows),
                  profiles={p: measure.summarize(rows, p) for p in measure.PROFILES},
                  ledgerSha256=sha256(ledger).hexdigest(), ruleSha256=sha256(probe.rule_text().encode()).hexdigest(),
                  engine=dict(**engine, os="one", arch="a", python="3.12.1", java="1", treeSitter="2"),
                  seconds={"elapsed": 1})
    groups = {str(c): dict(cases=1, noCandidateCases=0, editedCases=1, candidates=2,
                           needsReview=1, extraKept=0, missedEdits=0) for c in measure.MODELED}
    groups["999"] = dict(cases=1, noCandidateCases=1)
    total = Counter()
    for group in groups.values():
        total.update(group)
    methods = (compare.RULES / "methods.yml").read_text("utf-8")
    pr = dict(**common, overall=total, byCwe=groups, noCandidateCaseNumbers=[len(rows)],
              engine=dict(**engine, facts="symbols"), ledgerSha256="b" * 64,
              ruleSha256=sha256(methods.encode()).hexdigest(), seconds=1)
    (root / "cases.jsonl").write_bytes(ledger)
    (root / "report.json").write_bytes(full._encode(report))
    (root / "pr.json").write_bytes(full._encode(pr))
    full.coverage_csv(report, root / "coverage.csv")


def change(root, filename, keys, value):
    path = root / filename
    doc = node = json.loads(path.read_bytes())
    for key in keys[:-1]:
        node = node[key]
    node[keys[-1]] = value
    path.write_bytes(full._encode(doc))


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(suite, "_EXPECTED", dict(
            manifest_testcases=len(CWES), cwes=len(CWES), java_files=len(CWES))))
        self.rows = [record(n, c) for n, c in enumerate(CWES, 1)]
        self.a = Path(self.enterContext(TemporaryDirectory()))
        self.b = Path(self.enterContext(TemporaryDirectory()))
        write(self.a, self.rows)

    def test_only_platform_differences_and_counterfactual_losses(self):
        write(self.b, self.rows)
        for key, value in (("os", "two"), ("arch", "b"), ("python", "3.12.99")):
            change(self.b, "report.json", ["engine", key], value)
        change(self.b, "report.json", ["seconds"], {"elapsed": 13})
        change(self.b, "pr.json", ["seconds"], 2)
        csv = self.b / "coverage.csv"
        csv.write_bytes(csv.read_bytes().replace(b"\n", b"\r\n"))
        result = compare.compare(self.a, self.b)
        self.assertEqual((result["runs"], result["cases"], result["editedCases"]), (2, 7, 6))
        csv.write_bytes(csv.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "coverage.csv"):
            compare.compare(self.a, self.b)

    def test_raw_ledger_bytes_order_and_cross_run_site_identity(self):
        ledger = self.a / "cases.jsonl"
        ledger.write_bytes(ledger.read_bytes().replace(b"\n", b"\r\n"))
        with self.assertRaisesRegex(ValueError, "ledgerSha256"):
            compare.compare(self.a)
        write(self.a, self.rows[::-1])
        with self.assertRaisesRegex(ValueError, "order"):
            compare.compare(self.a)
        write(self.a, self.rows)
        self.rows[0]["siteSha256"] = "c" * 64
        write(self.b, self.rows)
        with self.assertRaisesRegex(ValueError, "ledgerSha256 differs"):
            compare.compare(self.a, self.b)

    def test_shared_errors_fail_even_with_identical_runs(self):
        for filename, keys, value, message in (
                ("report.json", ["dataset", "archive_sha256"], "f" * 64, "dataset"),
                ("report.json", ["coverage", "byCwe", "999", "files"], 2, "byCwe"),
                ("report.json", ["profiles", "basic", "overall", "combined", "tp"], 0, "profile"),
                ("report.json", ["coverage", "total", "guardedLostOverlapLines"], 1, "lostOverlapLines"),
                ("pr.json", ["overall", "missedEdits"], 1, "missedEdits"),
                ("pr.json", ["overall", "editedCases"], 4, "editedCases"),
                ("pr.json", ["noCandidateCaseNumbers"], [1], "PR counts"),
                ("pr.json", ["byCwe", "999", "cases"], 3, "PR counts")):
            with self.subTest(keys=keys), self.assertRaisesRegex(ValueError, message):
                write(self.a, self.rows)
                change(self.a, filename, keys, value)
                compare.compare(self.a, self.a)
        self.rows[0]["profiles"]["basic"]["scenarios"]["bad"] = [2, 0, 0]
        write(self.a, self.rows)
        with self.assertRaisesRegex(ValueError, "lostPositives"):
            compare.compare(self.a, self.a)

    def test_engine_rules_and_pr_digest_are_not_normalized_away(self):
        for filename, keys, value in (
                ("report.json", ["engine", "python"], "3.13.1"),
                ("report.json", ["engine", "treeSitter"], "3"),
                ("report.json", ["ruleSha256"], "d" * 64),
                ("pr.json", ["engine", "astGrep"], "ast-grep 2.0"),
                ("pr.json", ["ledgerSha256"], "e" * 64)):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                write(self.b, self.rows)
                change(self.b, filename, keys, value)
                compare.compare(self.a, self.b)
