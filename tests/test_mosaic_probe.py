"""Check a toy ordered-key exercise independently of registered scenes."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import mosaic_probe as p
from tests.test_sql_ordered_prefix import DDL, INDEX, READ


def demo():
    rows = []
    for i, (where, label, prefix) in enumerate((
            ("shade=7 AND edge>=2", "covered", [2]), ("edge=1", "uncovered", [0]),
            ("shade>7 AND shade=6", "empty", []), ("shade=layer", "unknown", []))):
        source = DDL+INDEX+READ+where+";"
        start = source.rindex("paper")
        rows.append(dict(file=f"D{i}.sql", language="sql", source=source, start=start, end=start+5,
                         id=str(i), expected=label, prefixes=prefix, split="pilot",
                         group="protection" if label == "unknown" else "regular"))
    return rows


class OrderedExercises(TestCase):
    def setUp(self):
        self.cases = demo()
        self.points = p._locations(self.cases)
        self.packet = p._capture(self.cases, self.points)

    def test_comparison_and_all_lengths(self):
        self.assertEqual(p.legacy(self.packet), p._capture(self.cases, self.points, baseline=True))
        grade = p._score(self.cases, self.packet)
        self.assertFalse(p.project(grade))
        old, new = (grade["total"][arm] for arm in ("before", "after"))
        self.assertEqual((old["unknown"], old["TP"], old["FP"]), (3, 1, 2))
        self.assertEqual((new["exact"], new["refused"], new["TP"], new["TN"]), (3, 1, 1, 2))
        forged = deepcopy(self.packet)
        fact = forged["answers"]["0"][1]["answer"]["facts"][p.FACT]
        fact.update(prefixes=[1], candidates=[[1]])
        self.assertEqual(p._score(self.cases, forged)["total"]["after"]["wrong"], 1)
        forged["answers"].pop("3")
        with self.assertRaises(ValueError):
            p._score(self.cases, forged)

    def test_no_credit_for_missing_or_false_guard(self):
        self.assertEqual(p._grade(self.cases[1], None), ("missed", False))
        self.assertEqual(p._grade(self.cases[3], None), ("guardFailures", False))
        sample = dict(self.cases[0], group="protection")
        self.assertEqual(p._grade(sample, self.packet["answers"]["0"][1]), ("guardFailures", False))

    def test_recount_costs(self):
        with patch.object(p, "boards", return_value=self.cases):
            jobs, expected, groups = p.workload(self.packet)
        self.assertEqual(len(jobs), 4)
        self.assertTrue(all("expected" not in j and "prefixes" not in j for j in jobs))
        with TemporaryDirectory() as tmp:
            raw = p.TIMER.measure(Path(tmp)/"sample.json", jobs)
            report = p.TIMER.summarize(raw, jobs, expected, p.cost.engine_digest(), groups)
            self.assertEqual((report["jobs"], report["pairs"]), (4, 24))
