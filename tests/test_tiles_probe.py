"""Independent classroom fixtures for the replay adapter, before opening the board."""
from copy import deepcopy
import unittest

from evaluation.quality import tiles_probe as p


def make():
    answer = dict(values=[8, 8, 2, 7, 7], shortfall=0, surplus=1, completeRows=2,
                  trailing=1, misses=[[1, 0, 1]])
    layout = dict(width=2, rows=2, equal=[[0, 1]])
    source = "SELECT 8, 8, 2, 7, 7"
    c = dict(id="test", language="sql", source=source + ";", file="paper.sql", start=0,
             end=len(source), group="regular", layout=layout, truth=answer)
    cases = [c]
    anchors = p.locator.positions(p.previous._selections(cases))
    return cases, dict(anchors=anchors, answers={"test": p.previous._execute(c, p._queries(c))})


class TilesProbeTests(unittest.TestCase):
    def test_complete(self):
        cases, packet = make()
        report = p._score(cases, packet)
        self.assertEqual(report["issues"], [])
        self.assertEqual(report["total"]["exact"], 1)
        self.assertEqual(report["details"][0]["predicted"],
                         dict(any=True, shortfall=False, surplus=True, trailing=True, misses=True))
        self.assertEqual(p.legacy(packet)["answers"]["test"], packet["answers"]["test"][:1])

    def test_detects_incomplete_results_and_metadata(self):
        cases, packet = make()
        for what in ("anchors", "lost", "abstained", "metric", "comparison", "width", "final"):
            changed = deepcopy(packet)
            pair = changed["answers"]["test"]
            fact = pair[1]["answer"]["facts"][p.FACT]
            if what == "anchors":
                changed["anchors"]["test"].clear()
            elif what == "lost":
                pair.pop()
            elif what == "abstained":
                pair[1]["reason"] = "unsupported"
            elif what == "metric":
                fact["metric"] = "other"
            elif what == "comparison":
                fact["comparison"] = "matches"
            elif what == "width":
                fact["layout"]["width"] = 6
            elif what == "final":
                fact["final"].clear()
            with self.subTest(what=what), self.assertRaises(ValueError):
                p._score(cases, changed)

    def test_wrong_answer_stays_in_score(self):
        cases, packet = make()
        packet["answers"]["test"][1]["answer"]["facts"][p.FACT]["layout"]["misses"] = []
        result = p._score(cases, packet)
        self.assertEqual(result["total"]["wrong"], 1)
        self.assertEqual(result["total"]["metrics"]["misses"]["refined"]["FN"], 1)
