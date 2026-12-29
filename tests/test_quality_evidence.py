"""Audit the historic projection without calling any external tools."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import unittest

from evaluation.quality import benchmark, evidence


BASE = evidence.ROOT / "results" / "initial"


class ProjectionTests(unittest.TestCase):
    def test_paired_timings_require_semantic_agreement(self):
        report = json.loads((BASE / "perf-quality13a.json").read_bytes())
        data = report["samples"]
        self.assertEqual(benchmark.stats(data), report["stats"])
        data["quality13a"][2]["reachability"][2] = "different"
        with self.assertRaises(ValueError):
            benchmark.stats(data)
        data["quality13a"].pop()
        with self.assertRaises(ValueError):
            benchmark.stats(data)

    def test_reference_projection_is_reproducible(self):
        with (BASE / "quality13-facts.csv").open(encoding="utf-8", newline="") as stream:
            recorded = [{k: v if k in ("language", "contract") else int(v) for k, v in r.items()}
                        for r in csv.DictReader(stream)]
        rows = evidence.project(BASE)
        self.assertEqual(rows, recorded)
        self.assertEqual(evidence.coverage(rows),
                         dict(current=957, originalExercises=85, anyExercise=92, open=865,
                              factOnly=[195, 196, 456, 457, 681, 1047, 1054], factCells=27))
        self.assertTrue(all(r["positive"] and r["negative"] and r["language"] != "sql" for r in rows))
        self.assertEqual(sum(r["positive"] for r in rows if r["cwe"] == 195), 45)
        self.assertEqual(sum(r["positive"] for r in rows if r["cwe"] == 196), 27)
        self.assertEqual(sum(r["positive"] for r in rows if r["cwe"] == 681), 1020)
        self.assertEqual(sum(r["positive"] for r in rows if r["cwe"] == 457), 22)
        self.assertEqual(sum(r["negative"] for r in rows if r["cwe"] == 457), 34)
        expanded = json.loads((BASE / "expanded.json").read_bytes())["slice"]["unique"]
        self.assertEqual(sum(r.get("negative", 0) for r in expanded.values()), 43)
        self.assertEqual(expanded["go"]["negative"], 9)
        self.assertFalse(expanded["go"].get("positive"))

    def test_dont_count_controls_as_labelled_unknown(self):
        rows = [("java", "a", None, "miss", 0), ("java", "b", None, "keep", 0),
                ("java", "c", True, "unknown", 0), ("cpp", "d", None, "unknown", 0)]
        self.assertEqual(evidence._boundary(rows + rows), {"cpp": 1})

    def test_evidence_is_frozen_even_for_negative_experiments(self):
        data = (BASE / "summary.json").read_bytes()
        self.assertEqual(sha256(data).hexdigest(),
                         "1effc3a087a33ed4699dc9ca19323668f7918fd549a3a19827751b229f6d5a99")
        report = json.loads(data)
        self.assertEqual(len(report["evidence"]), 18)
        self.assertEqual(report["rejectedPolicy"], dict(fewerNegativeReviews=0, fewerReviews=4, lostPositives=4))
        raw = json.loads(evidence._file(BASE, report, "write-trial.json"))
        self.assertEqual(raw["delta"], report["rejectedPolicy"])
        self.assertEqual(raw["syntax"]["badMiss"], 62)
        self.assertEqual(raw["obligations"]["badMiss"], 66)
        before = json.loads(evidence._file(BASE, report, "anchors.json"))["results"]["initialization"]
        self.assertEqual(sum(v.get("syntaxMiss", 0) for v in before["unique"].values()), 5)
        self.assertEqual(report["expansion"]["newLocations"], 11)
        self.assertEqual(report["expansion"]["recoveredPositive"], 5)
        report["evidence"]["write-trial.json"] = "0" * 64
        with self.assertRaises(ValueError):
            evidence._file(BASE, report, "write-trial.json")

    def test_no_silent_duplicates_or_metadata_as_language(self):
        row = {"cwe": 456, "language": "cpp"}
        for invalid in ([row, row], [dict(row, cwe=0)], [dict(row, language="coverage")]):
            with self.assertRaises(ValueError):
                evidence.coverage(invalid)
