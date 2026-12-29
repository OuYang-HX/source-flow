"""Offline audit of the two-sided projection, including all partial cases."""
import csv
import json
from pathlib import Path
import shutil
import statistics
import tempfile
import unittest

from evaluation.quality import advanced, advanced_evidence as overlay, benchmark, evidence
from evaluation.quality.operator_trial import _population

REFERENCE = evidence.ROOT / "results" / "advanced"


class ExtendedEvidenceTests(unittest.TestCase):
    def test_all_performance_windows_include_semantic_checks(self):
        for name in ("timing-advbase", "timing-advbase-2", "timing-advbase-alt"):
            report = json.loads((REFERENCE / (name + ".json")).read_bytes())
            self.assertEqual(benchmark.stats(report["samples"]), report["stats"])
        report = json.loads((REFERENCE / "operator-timings.json").read_bytes())
        main = json.loads((REFERENCE / "summary.json").read_bytes())
        self.assertEqual(main["evidence"]["operator.json"], report["sha256"])
        self.assertEqual(len(report["samplesNs"]), 7)
        for group in ("plain", "screen"):
            for phase in ("first", "repeat"):
                ns = [row[group][phase + "Ns"] for row in report["samplesNs"]]
                self.assertEqual(round(statistics.median(ns) / 1e6, 3), report["totalsMs"][group][phase])

    def test_calibration_controls_are_distinct_from_independent_set(self):
        self.assertEqual(advanced._locked("primitive-v1")["totals"],
                         {"total": 484, "abstained": 18, "correct": 178, "unknown": 288})
        self.assertEqual(len(advanced._locked("independent-observations")), 20)
        self.assertEqual(len(advanced._locked("independent-boundaries")), 20)

    def test_catalog_does_not_inherit_or_duplicate(self):
        with (REFERENCE / "facts.csv").open(encoding="utf-8", newline="") as stream:
            all_rows = [{k: v if k in ("language", "contract") else int(v) for k, v in row.items()}
                        for row in csv.DictReader(stream)]
        details = json.loads((REFERENCE / "coverage.json").read_bytes())
        extra, calls = overlay.extend(REFERENCE)
        first = evidence.project(REFERENCE.parent / "initial")
        self.assertEqual(sorted(first + extra, key=lambda r: (r["cwe"], r["language"])), all_rows)
        self.assertEqual(evidence.coverage(all_rows), details["coverage"])
        self.assertEqual((len(first), len(extra), len(all_rows)), (27, 27, 54))
        self.assertEqual((details["coverage"]["anyExercise"], details["coverage"]["open"]), (101, 856))
        self.assertEqual(calls, details["argumentCounts"])
        self.assertEqual(calls["python"]["broaderNegativeRetained"], 7)
        self.assertEqual(calls["python"]["negativeRetained"], 0)
        self.assertNotIn(("javascript", 685), [(r["language"], r["cwe"]) for r in extra])
        self.assertNotIn(("c", 1335), [(r["language"], r["cwe"]) for r in extra])
        with self.assertRaisesRegex(ValueError, "same engine"):
            overlay.project(REFERENCE.parent / "initial", REFERENCE)

    def test_actual_operator_positions_are_locked(self):
        rows = list(_population(REFERENCE / "syntax"))
        self.assertEqual((len(rows), sum(len(r[2]) for r in rows)), (2099, 3477))
        report = json.loads((REFERENCE / "summary.json").read_bytes())["operator"]
        for name, total, unlabelled in [("shifts", 2141, 990), ("quotients", 1336, 388)]:
            group = report["counts"][name]
            self.assertEqual(group["positions"], total)
            self.assertEqual(group["otherBefore"], unlabelled)
            self.assertEqual(group["ungradedSkipped"], 1)
            self.assertEqual(group["otherAfter"], 0)
            self.assertEqual(group.get("positiveLost", 0), 0)
            self.assertEqual(group.get("negativeSkipped", 0), 0)

    def test_reject_changed_selectors_scores_and_dropped_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test"
            shutil.copytree(REFERENCE, path)
            for relative in ("syntax/java.yml", "syntax/observations.jsonl", "arity.json", "architecture.json"):
                source = path / relative
                frozen = source.read_bytes()
                source.write_bytes(frozen[:-5])
                with self.subTest(path=relative), self.assertRaises(ValueError):
                    overlay.extend(path)
                source.write_bytes(frozen)

    def test_invalid_numeric_bounds_fail_closed(self):
        for a, b, c in ((False, 0, 1), (1, 3, 2), (1, -1, 2), (1, 0, "2")):
            with self.assertRaisesRegex(ValueError, "invalid count interval"):
                overlay._range_violation({"arguments": a, "minArgs": b, "maxArgs": c})
