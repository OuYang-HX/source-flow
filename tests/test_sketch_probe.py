"""Pilot pairs separate from the registered exercise generator."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import sketch_probe as p


def demo():
    body = ("def mark(a, b):\n    return a\n\n"
            "def paint():\n    picked = mark(11, 13)\n    return picked\n")
    change = dict(same=body, move="\n"+body, redirect=body.replace("return a", "return b"),
                  opaque=body.replace("return a", "return a+b"))
    return [dict(id=str(i), before=body, after=changed, kind=kind, split="pilot",
                 file="board.py", language="python") for i, (kind, changed) in enumerate(change.items())]


class Demo(TestCase):
    def setUp(self):
        self.cases = demo()
        self.points = p._points(self.cases, None)
        self.packet = p._capture(self.cases, self.points)

    def test_scoring_does_not_consume_unknowns_as_correct_suppressions(self):
        report = p._score(self.cases, self.packet)
        self.assertEqual(p.legacy(self.packet), p._capture(self.cases, self.points, baseline=True))
        summaries = report["total"]
        self.assertEqual(summaries["before"]["pending"], 4)
        self.assertEqual((summaries["after"]["exact"], summaries["after"]["pending"]), (4, 2))
        self.assertEqual(summaries["after"]["unresolved"], 1)
        self.assertEqual(summaries["after"]["unsafeSuppression"], 0)
        self.assertEqual(summaries["after"]["fp"], 0)
        self.assertEqual(summaries["after"]["fn"], 0)
        for key in ("0", "2"):
            points = deepcopy(self.points)
            points[key]["before"] = []
            changed = p._capture(self.cases, points)
            scores = p._score(self.cases, changed)["total"]["after"]
            self.assertEqual((scores["total"], scores["missed"]), (4, 1))
            self.assertEqual(scores["fn"], int(key == "2"))
        corrupt = deepcopy(self.packet)
        corrupt["answers"].pop("3")
        with self.assertRaises(ValueError):
            p._score(self.cases, corrupt)

    def test_unknown_and_counterexample_are_distinct(self):
        rows = [dict(expected="impacted", before="impacted", after="unchanged"),
                dict(expected="unchanged", before="unresolved", after="unresolved")]
        stats = p._counts(rows, "after")
        self.assertEqual((stats["fn"], stats["fp"], stats["regressions"]), (1, 1, 1))
        self.assertEqual((stats["unsafeSuppression"], stats["unresolved"]), (1, 1))

    def test_workload_has_no_labels_and_is_replayable(self):
        with patch.object(p, "boards", return_value=self.cases):
            jobs, expected, groups = p.workload(self.packet)
        self.assertTrue(all(set(j) == {"id", "file", "before", "after"} for j in jobs))
        self.assertEqual([len(groups[x]) for x in ("regular", "protection")], [3, 1])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "trial.json"
            p.TIMER.measure(path, jobs)
            result = p.TIMER.summarize(path, jobs, expected, p.cost.engine_digest(), groups)
            self.assertEqual(result["jobs"], 4)
            expected["after"]["1"]["sha256"] = "0"*64
            with self.assertRaises(ValueError):
                p.TIMER.summarize(path, jobs, expected, p.cost.engine_digest(), groups)
