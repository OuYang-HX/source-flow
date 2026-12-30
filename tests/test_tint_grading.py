import unittest

from evaluation.quality.tint_grading import grade


def case(key, value, group="regular"):
    return dict(id=key, expected=value, guard=group == "protection", group=group, family="colors")


class ScalarGradingTests(unittest.TestCase):
    def test_retained_denominators_and_actual_null(self):
        cases = [case("n", None), case("a", 1), case("b", 0), case("c", -2),
                 case("flag", None, "protection"), case("limit", 0, "holdout")]
        old = {"n": dict(reason="solved", value=None), "a": dict(reason="solved", value=None),
               "b": dict(reason="indeterminate"), "flag": dict(reason="unsupported"),
               "limit": dict(reason="exhausted")}
        new = {"n": dict(reason="unsupported"), "a": dict(reason="solved", value=1),
               "b": dict(reason="solved", value=None), "flag": dict(reason="solved", value=None),
               "limit": dict(reason="solved", value=0)}
        scores = grade(cases, set(old), dict(before=old, after=new))
        primary = scores["total"]["regular"]
        self.assertEqual(primary["total"], 4)
        for key in ("newlyExact", "fixedWrong", "lostExact", "newlyWrong"):
            self.assertEqual(primary[key], 1)
        self.assertEqual(primary["after"]["missed"], 1)
        self.assertEqual(scores["total"]["protection"]["before"]["refused"], 1)
        self.assertEqual(scores["total"]["protection"]["after"]["wrong"], 1)
        self.assertEqual(scores["total"]["train"]["total"], 0)
        self.assertEqual(scores["total"]["holdout"]["newlyExact"], 1)

    def test_no_collapsed_keys_or_truthy_values(self):
        c = case("a", 1)
        solved = {"a": dict(reason="solved", value=1)}
        with self.assertRaises(ValueError):
            grade([c, c], {"a"}, dict(before=solved, after=solved))
        for data in ({}, {"a": None}, {"a": dict(reason="solved", value=True)},
                     {"a": dict(reason="complete")}):
            with self.subTest(answer=data), self.assertRaises(ValueError):
                grade([c], {"a"}, dict(before=solved, after=data))
