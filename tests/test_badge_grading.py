import json
import unittest

from evaluation.quality.badge_grading import grade


MIXED = dict(status="mixed", states=[[0, 1], [0, 2]], counts=[3, 1])


def case(key, rows, language="python"):
    return dict(id=key, language=language, file="colors", start=1, end=5,
                group="protection" if rows is None else "regular", rows=rows)


class BadgeTests(unittest.TestCase):
    def setUp(self):
        self.item = case("a", [[0, 2]] + [[0, 1]] * 3)
        self.points = {"a": [[1, 5]]}
        self.results = dict(before={"a": MIXED}, after={"a": MIXED})

    def test_histogram_and_queue(self):
        for change, queue in [({"counts": [1, 3]}, "TP"), ({"status": "all"}, "FN"),
                              ({"status": "none"}, "TP")]:
            self.results["after"]["a"] = dict(MIXED, **change)
            report = grade([self.item], self.points, self.results)
            json.dumps(report)
            stats = report["total"]["regular"]
            self.assertEqual(stats["before"]["exact"], 1)
            after = stats["after"]
            self.assertEqual((after["wrong"], after["regressions"], after[queue]), (1, 1, 1))
            self.assertEqual(after["confusion"]["mixed"][change.get("status", "mixed")], 1)

    def test_same_offsets_separate_ids(self):
        cases = [self.item, case("b", [[0, 0]] * 4, "java"), case("c", [[2, 0]] * 4)]
        points = {"a": [[1, 4], [2, 5]], "b": [[1, 5]], "c": [[1, 5]]}
        before = {"b": None, "c": None}
        after = {"b": dict(status="all", states=[[0, 0]], counts=[4]),
                 "c": dict(status="none", states=[[2, 0]], counts=[4])}
        report = grade(cases, points, dict(before=before, after=after))
        stats = report["total"]["regular"]
        self.assertEqual(report["languages"]["java"]["regular"]["before"]["FP"], 1)
        self.assertEqual(stats["before"]["unresolved"], 2)
        self.assertEqual([stats["after"][k] for k in ("TN", "TP", "FN", "sent", "missed", "exact")],
                         [1, 1, 1, 1, 1, 2])
        before["a"] = None
        with self.assertRaises(ValueError):
            grade(cases, points, dict(before=before, after=after))

    def test_protection(self):
        report = grade([case("a", None), case("b", None)], {"a": [[1, 5]], "b": []},
                       dict(before={"a": None}, after={"a": MIXED}))
        stats = report["total"]["protection"]
        self.assertEqual(stats["before"]["refused"], 1)
        self.assertEqual(stats["after"], dict(total=2, refused=0, missed=1, wrong=1, regressions=1))

    def test_strict_integers(self):
        for change in (dict(counts=[3, True]), dict(states=[[False, 1], [0, 2]])):
            self.results["after"]["a"] = dict(MIXED, **change)
            with self.assertRaises(ValueError):
                grade([self.item], self.points, self.results)
        self.results["after"]["a"] = None
        with self.assertRaises(ValueError):
            grade([self.item], {"a": [[True, 5]]}, self.results)
        self.item["rows"][0][0] = False
        with self.assertRaises(ValueError):
            grade([self.item], self.points, self.results)
