import unittest
from copy import deepcopy

from evaluation.quality.brush_grading import grade


def draw(failed):
    return {"enabled": [["passed", 2, failed]], "disabled": [["skipped", 2, False]]}


def case(key, truth):
    return dict(id=key, language="java", file="Drawing.java",
                source="/*画*/assert ink;", start=7, end=18, family="ink",
                group="regular" if truth else "protection", truth=truth)


class BrushTest(unittest.TestCase):
    def setUp(self):
        self.cases = [case("p", draw(True)), case("n", draw(False)),
                      case("m", draw(True)), case("u", draw(False)), case("s", None)]
        self.cases[-1]["family"] = "guard"
        self.anchors = {c["id"]: [[0, 2], [7, 18]] for c in self.cases}
        self.anchors["m"] = [[7, 17]]
        self.results = dict(before=dict(p=draw(True), n=draw(False), u=None, s=None),
                            after=dict(p=draw(False), n=None, u=draw(False), s=draw(True)))

    def score(self):
        return grade(self.cases, self.anchors, self.results)

    def test_summary(self):
        result = self.score()
        total = result["overall"]
        self.assertEqual(total["queues"], dict(
            syntax=dict(TP=1, FP=2, TN=0, FN=1, sent=3),
            before=dict(TP=1, FP=1, TN=1, FN=1, sent=2),
            after=dict(TP=0, FP=1, TN=1, FN=2, sent=1)))
        arm = total["arms"]["after"]
        self.assertEqual(arm["cases"], dict(exact=1, wrong=1, unresolved=1, unlocated=1))
        self.assertEqual(arm["rows"]["disabled"]["exact"], 2)
        self.assertEqual(result["by_family"]["guard"]["arms"]["before"]["protection_pass"], 1)
        self.assertEqual(result["regressions"]["p"], ["enabled[0]", "case", "queue"])
        self.assertEqual(set(result["regressions"]), {"p", "n", "s"})
        self.assertEqual(result["cases"]["p"]["after"]["errors"][0]["actual"],
                         ["passed", 2, False])

    def test_unlocated_protection(self):
        self.anchors["s"] = []
        for arm in self.results.values():
            del arm["s"]
        self.assertEqual(self.score()["overall"]["arms"]["before"]["protection_fail"], 1)

    def test_pairing(self):
        value = dict(enabled=[["earlierStop", 0, False], ["stopped", 1, True],
                              ["returned", 0, False], ["bypassed", 0, False]],
                     disabled=[["returned", 0, False], ["skipped", 3, False],
                               ["returned", 0, False], ["bypassed", 0, False]])
        for arm in self.results.values():
            arm["s"] = deepcopy(value)
        self.score()
        self.results["before"]["s"]["disabled"][2][0] = "bypassed"
        with self.assertRaises(ValueError):
            self.score()

    def test_invalid(self):
        for row in (["passed", True, False], ["passed", 1, True], ["stopped", 2, True],
                    ["passed", 3, False], ["passed", 2, 0], ["skipped", 2, False],
                    ["returned", 0, False], ["stopped", 1, False], ["other", 0, False]):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.results["before"]["p"]["enabled"][0] = row
                self.score()

    def test_shape(self):
        for change in (lambda: self.anchors["p"].append([3, 5]),
                       lambda: self.anchors["p"].append([7, 18]),
                       lambda: self.anchors["s"].append([0, 2]),
                       lambda: self.cases.append(self.cases[0]),
                       lambda: self.results["before"].update(m=None),
                       lambda: self.results.pop("after"),
                       lambda: self.anchors.pop("m"),
                       lambda: self.results["after"].update(p={k: v * 2 for k, v in draw(True).items()}),
                       lambda: self.cases[0].update(end=True),
                       lambda: self.results["before"]["p"]["disabled"][0].__setitem__(2, True)):
            self.setUp()
            change()
            with self.assertRaises(ValueError):
                self.score()
