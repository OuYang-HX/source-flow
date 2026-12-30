import json
import unittest

from evaluation.quality.nest_grading import grade


def toy(key="a", lang="ink", counts=(0, 3)):
    return dict(id=key, language=lang, start=1, end=9, nMax=1, maximum=2,
                group="protection" if counts is None else "regular",
                counts=None if counts is None else list(counts), extra=True)


def solved(value):
    return dict(reason="solved", count=str(value),
                comparison="within" if value <= 2 else "exceeded")


class TestGrade(unittest.TestCase):
    def test_queue_and_denominators(self):
        cases = [toy(), toy("b"), toy("c", "pen"), toy("d", "pen")]
        anchors = {k: [[1, 9]] for k in "abd"}
        anchors["c"] = [[2, 8], [1, 8]]
        results = dict(a=[solved(3), solved(2)], b=[solved(2), dict(reason="exhausted")],
                       d=[solved(0), solved(3)])
        report = grade(cases, anchors, results)
        self.assertEqual(json.dumps(report), json.dumps(grade(cases[::-1], anchors, results)))
        total = report["total"]["regular"]
        self.assertEqual(total, dict(
            cases=4, allCorrect=1, rows=8, hits=6, misses=2, positives=4, negatives=4,
            countCorrect=2, countWrong=3, comparisonCorrect=3, comparisonWrong=2, unknown=1,
            baseline=dict(TP=3, FP=3, TN=1, FN=1, queued=6),
            refined=dict(TP=2, FP=1, TN=3, FN=2, queued=3)))
        self.assertEqual(report["byLanguage"]["pen"]["regular"]["misses"], 2)
        self.assertEqual([issue["reason"] for issue in report["issues"]],
                         ["wrong_count"] * 3 + ["exhausted", "miss"])

    def test_protection(self):
        cases = [toy(k, counts=None) for k in "abc"]
        anchors = dict(a=[[1, 9]], b=[[1, 9]], c=[])
        results = dict(a=[dict(reason="unsupported"), dict(reason="indeterminate")],
                       b=[dict(reason="exhausted"), solved(0)])
        report = grade(cases, anchors, results)
        self.assertEqual(report["total"]["regular"]["rows"], 0)
        self.assertEqual(report["total"]["protection"],
                         dict(cases=3, passed=1, rows=6, hits=4, misses=2, rejected=3, solved=1))
        self.assertEqual([c["passed"] for c in report["protection"]], [True, False, False])

    def test_invalid_inputs(self):
        anchors, results = {"a": [[1, 9]]}, {"a": [solved(0), solved(3)]}
        invalid = [([toy(), toy()], anchors, results), ([toy()], {}, {}),
                   ([toy()], anchors, {}), ([toy()], {"a": []}, results),
                   ([toy()], {"a": [[1, 9]] * 2}, results),
                   ([toy()], {"a": [[True, 9]]}, results),
                   ([toy()], anchors, {"a": [solved(0)]}),
                   ([toy()], anchors, dict(results, other=[]))]
        for field, value in [("nMax", True), ("maximum", -1), ("maximum", False),
                             ("counts", [False, 3]), ("counts", [0]), ("start", 9),
                             ("end", 1.5), ("group", "protection"), ("language", "")]:
            invalid.append(([{**toy(), field: value}], anchors, results))
        for row in [None, dict(reason="unknown"), dict(reason="unsupported", count="0"),
                    dict(solved(3), comparison="within"), dict(solved(0), extra=False),
                    *(dict(solved(0), count=v) for v in [0, True, "00", "-1", "１", "1\n"])]:
            invalid.append(([toy()], anchors, {"a": [row, solved(3)]}))
        for args in invalid:
            with self.subTest(args=args), self.assertRaises(ValueError):
                grade(*args)
