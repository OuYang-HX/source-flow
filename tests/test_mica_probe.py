"""Repeat the audit using independent examples, separate from the locked set."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import mica_probe as p


def samples():
    result = []
    for i, (expr, ranges, nulls, count, answer) in enumerate((
            ("m BETWEEN 2 AND 9", [[2, 9]], [], 80000, "over"),
            ("m IN (3, NULL)", [[3, 3]], [[0, 2], [4, 300]], 10000, "within"),
            ("m + 2 = 7", None, None, None, "unknown"))):
        source = f"-- 宽度\nSELECT m FROM canvas WHERE {expr};"
        result.append(dict(source=source, start=source.encode().index(b"WHERE"), end=len(source.encode())-1,
                           group="regular" if count is not None else "protection", expected=answer,
                           split="calibration", id=str(i), file=f"view{i}.sql",
                           contract=dict(column="m", minKey=0, maxKey=300, rowsPerKey=10000, maximumRows=10000),
                           ranges=ranges, unknownRanges=nulls, rows=count))
    return result


class RangeAudit(TestCase):
    def setUp(self):
        self.cases = samples()
        self.points = p._locations(self.cases)
        self.record = p._capture(self.cases, self.points)

    def test_split_finite_baseline_versus_one_range_request(self):
        self.assertEqual(p.legacy(self.record), p._capture(self.cases, self.points, True))
        scores = p._score(self.cases, self.record)
        self.assertFalse(scores["regressions"])
        self.assertEqual(p.project(scores), [])
        for name, n in (("before", 6), ("after", 3)):
            group = scores["total"][name]
            self.assertEqual((group["exact"], group["TP"], group["TN"], group["refused"], group["requests"]),
                             (2, 1, 1, 1, n))

    def test_lost_target_is_not_a_solver_success(self):
        self.cases[0]["start"] += 1
        scores = p._score(self.cases, p._capture(self.cases, self.points))
        self.assertEqual(scores["total"]["after"]["missed"], 1)
        self.assertEqual(scores["total"]["after"]["FN"], 1)

    def test_wrong_bins_rejected_even_if_threshold_agrees(self):
        record = deepcopy(self.record)
        part = record["answers"]["1"][1][0]["answer"]["facts"][p.FACT]
        part["unknownRanges"][0][0] += 1
        with self.assertRaises(ValueError):
            p._score(self.cases, record)
        self.cases[0]["ranges"] = [[3, 10]]
        self.assertEqual(p._score(self.cases, self.record)["total"]["after"]["wrong"], 1)

    def test_a_false_exclusion_is_an_error_and_regression(self):
        self.record["answers"]["0"][1][0]["answer"]["facts"][p.FACT]["comparison"] = "within"
        result = p._score(self.cases, self.record)
        self.assertEqual(result["regressions"], ["0"])
        self.assertEqual(result["total"]["after"]["FN"], 1)

    def test_checked_schedule_and_outputs(self):
        with patch.object(p, "boards", return_value=self.cases), TemporaryDirectory() as folder:
            jobs, expected, groups = p.workload(self.record)
            path = Path(folder) / "readings.json"
            p.TIMER.measure(path, jobs)
            summary = p.TIMER.summarize(path, jobs, expected, p.cost.engine_digest(), groups)
            self.assertEqual((summary["jobs"], summary["pairs"]), (3, 24))
            expected["after"]["0"] = dict(decisions=[])
            with self.assertRaises(ValueError):
                p.TIMER.summarize(path, jobs, expected, p.cost.engine_digest(), groups)
