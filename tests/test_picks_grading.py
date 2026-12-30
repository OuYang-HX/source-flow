import json
import unittest

from evaluation.quality.picks_grading import grade


def case(key="x", truth="must", language="python"):
    return dict(id=key, language=language, file="toy", source="例🙂!",
                start=3, end=7, left="a", right="b",
                group="regular" if truth else "protection", truth=truth)


class TestGrade(unittest.TestCase):
    def test_review(self):
        rows = [case("b"), case("a", "may"), case("d", "distinct"),
                case("m", "may", "java"), case("e", "distinct", "java")]
        anchors = {r["id"]: [[0, 3], [3, 7]] for r in rows}
        anchors["m"] = [[0, 7]]
        anchors["e"] = []
        answers = dict(before=dict(b="must", a="may", d="unknown"),
                       after=dict(b="unknown", a="distinct", d="must"))
        output = grade(rows, anchors, answers)
        self.assertEqual(output, json.loads(json.dumps(output)))
        self.assertEqual([r["id"] for r in output["details"]], list("badme"))
        total = output["total"]
        self.assertEqual(total["regressedIds"], ["b", "a"])
        self.assertEqual(total["newErrorIds"], ["a", "d"])
        self.assertEqual(total["queues"]["raw"], dict(TP=2, FP=1, FN=1, TN=1))
        self.assertEqual(total["queues"]["before"], total["queues"]["raw"])
        self.assertEqual(total["queues"]["after"], dict(TP=1, FP=1, FN=2, TN=1))
        self.assertEqual(output["byLanguage"]["java"]["regular"]["before"]["missed"], 2)
        after = total["regular"]["after"]
        self.assertEqual(after["confusion"]["may"]["distinct"], 1)
        self.assertEqual(after["confusion"]["distinct"]["must"], 1)
        self.assertEqual([after[k] for k in ("total", "exact", "wrong", "unknown",
                                             "missed", "falseMust", "falseDistinct")],
                         [5, 0, 2, 1, 2, 1, 1])

    def test_protection(self):
        result = grade([case("x", None), case("y", None)],
                       dict(x=[[3, 7], [7, 8]], y=[]),
                       dict(before=dict(x="unknown"), after=dict(x="may")))
        total = result["total"]
        self.assertEqual(total["protection"]["before"],
                         dict(total=2, passed=1, failed=1, asserted=0, missed=1))
        self.assertEqual(total["protection"]["after"]["failed"], 2)
        self.assertEqual(total["newErrorIds"], ["x"])
        self.assertFalse(any(sum(q.values()) for q in total["queues"].values()))

    def test_invalid(self):
        row, anchors = case(), dict(x=[[3, 7]])
        answers = dict(before=dict(x="must"), after=dict(x="may"))
        for changes in [dict(start=True), dict(end=False), dict(start=1),
                        dict(end=8.0), dict(truth="unknown"), dict(group="protection"),
                        dict(language="xyz"), dict(left=""), dict(extra=1)]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                grade([dict(row, **changes)], anchors, answers)
        for rows in ([], [row, row], [None], [{}], (row,)):
            with self.assertRaises(ValueError):
                grade(rows, anchors, answers)
        for bad in ({}, dict(anchors, y=[]), dict(x=[]), dict(x=None)):
            with self.assertRaises(ValueError):
                grade([row], bad, answers)
        for pair in ([True, 3], [0, False], [-1, 3], [3, 4], [7, 7], [7, 3],
                     [7, 9], [0], (0, 3), [3, 7]):
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                grade([row], dict(x=[[3, 7], pair]), answers)
        for bad in ({}, dict(answers, extra={}), dict(answers, before={}),
                    dict(answers, after=dict(x="bad")), dict(answers, after=dict(x=[])),
                    dict(answers, before=dict(x="must", y="may"))):
            with self.assertRaises(ValueError):
                grade([row], anchors, bad)
