"""Cross-check the published, source-free Juliet tables without a download."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import unittest

from evaluation.cwe import juliet, probe


ROOT = Path(__file__).resolve().parents[1] / "evaluation" / "cwe" / "results"


def rows(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            yield {k: int(v) if v else None for k, v in row.items()}


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((ROOT / "summary.json").read_bytes())
        cls.data = list(rows("coverage.csv"))

    def test_full_suite_coverage_and_scenario_matrices(self):
        s = self.summary
        self.assertEqual(s["dataset"]["archive_sha256"], juliet.SHA256)
        self.assertEqual(s["ruleSha256"], sha256(probe.rule_text().encode()).hexdigest())
        self.assertEqual(len(self.data), 112)
        self.assertEqual(len({r["cwe"] for r in self.data}), 112)
        self.assertEqual([r["cwe"] for r in self.data if r["modeled"]], s["modeled"])
        self.assertEqual((s["coverage"]["cases"], s["coverage"]["files"]), (28881, 46177))
        for name, count in s["coverage"].items():
            self.assertEqual(sum(r[name] for r in self.data), count, name)
        for profile, result in s["profiles"].items():
            for stage in ("baseline", "combined"):
                for metric in ("reviews", "tp", "fp", "tn", "fn"):
                    field = f"{profile}_{stage}_{metric}"
                    total = 0
                    for row in self.data:
                        if not row["modeled"]:
                            self.assertIsNone(row[field])
                            continue
                        total += row[field]
                        self.assertEqual(row[field], result["byCwe"][str(row["cwe"])][stage][metric])
                    self.assertEqual(total, result["overall"][stage][metric])
            self.assertEqual(result["overall"]["delta"]["lostPositives"], 0)
            self.assertEqual(s["coverage"][profile + "LostOverlapLines"], 0)

    def test_full_pr_denominators_and_no_lost_edits(self):
        expected = {row["cwe"]: row["cases"] for row in self.data}
        totals = Counter()
        for row in rows("pr.csv"):
            self.assertEqual(row["cases"], expected.pop(row.pop("cwe")))
            self.assertEqual(row["editedCases"], row["cases"])
            self.assertEqual(row["missedEdits"], 0)
            self.assertEqual(row["needsReview"], row["editedCases"] + row["extraKept"])
            self.assertLessEqual(row["needsReview"], row["candidates"])
            totals.update(row)
        self.assertFalse(expected)
        self.assertEqual(dict(totals), self.summary["pr"]["overall"])
