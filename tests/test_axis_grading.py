"""Synthetic annotations on inert UTF-8 text."""
import json
import unittest
from copy import deepcopy

from evaluation.quality.axis_grading import grade


def route(start):
    return dict(terminal=[start, start + 1], links=[])


def item(uid="one", start=3):
    return dict(id=uid, language="text", file="dots", source="点5 5 x",
                start=7, end=8, group="regular", focus=[3, 4],
                routes=[route(start)])


def compare(case, after):
    return grade([case], {"one": [[7, 8]]},
                 dict(before={"one": case["routes"]}, after={"one": after}))


class AxisGradingTest(unittest.TestCase):
    def test_position_and_multiplicity(self):
        case = item()
        case["routes"] *= 2
        result = compare(case, [route(5), route(3), route(5)])
        json.dumps(result)
        stats = result["total"]["regular"]
        self.assertEqual(stats["regressions"], 1)
        self.assertEqual(stats["after"], dict(
            correct_paths=1, missing_paths=1, extra_paths=2,
            correct=0, wrong=1, unknown=0, missed=0, tp=1, tn=0, fp=0, fn=0))
        self.assertEqual(compare(item(), [route(5)])["total"]["regular"]["after"]["fn"], 1)

    def test_order_and_formal(self):
        case = item()
        case["source"] += " f(a) a g(b) b"
        case["routes"][0]["links"] = [
            dict(index=0, call=[16, 20], argument=[18, 19],
                 formal=[18, 19], returned=[21, 22]),
            dict(index=1, call=[9, 13], argument=[11, 12],
                 formal=[11, 12], returned=[14, 15])]
        case["routes"].append(route(5))
        def status(paths):
            return compare(case, paths)["records"][0]["after"]["status"]
        self.assertEqual(status(case["routes"][::-1]), "correct")
        changed = deepcopy(case["routes"])
        links = changed[0]["links"]
        links.reverse()
        self.assertEqual(status(changed), "wrong")
        links.reverse()
        links[0]["index"] = 1
        self.assertEqual(status(changed), "wrong")
        links[0]["index"] = 0
        links[0]["formal"] = [11, 12]
        self.assertEqual(status(changed), "wrong")
        links[0]["index"] = False
        with self.assertRaises(ValueError):
            status(changed)

    def test_unknown_miss_and_protection(self):
        cases = [item("a"), item("b", 5), item("c"), item("d", 5)]
        cases.extend(dict(item(uid), group="protection", language="other",
                          routes=None) for uid in "efg")
        points = {k: [[5, 8]] if k in "cg" else [[7, 8]] for k in "abcdefg"}
        before = dict.fromkeys("abdef")
        result = grade(cases, points, dict(before=before,
                                          after=dict(before, e=[], d=[route(5)])))
        stats = result["languages"]["text"]["regular"]
        self.assertEqual(stats["before"]["unknown"], 3)
        self.assertEqual(stats["before"]["missing_paths"], 4)
        self.assertEqual(stats["after"]["missed"], 1)
        for key in ("tp", "fp", "tn", "fn"):
            self.assertEqual(stats["after"][key], 1)
        guard = result["total"]["protection"]
        self.assertEqual(guard["regressions"], 1)
        self.assertEqual(guard["after"], dict(abstained=1, missed=1, overclaimed=1))

    def test_invalid_inputs(self):
        for span in ([1, 3], [0, True], [3.0, 4], [-1, 0], [7, 9], [3, 3], [5, 3]):
            with self.subTest(span=span), self.assertRaises(ValueError):
                compare(item(), [dict(route(3), terminal=span)])
        for arm in ({}, {"one": None, "other": None}):
            with self.assertRaises(ValueError):
                grade([item()], {"one": [[7, 8]]}, dict(before=arm, after=arm))
        with self.assertRaises(ValueError):
            grade([item()], {"one": []}, dict(before={}, after={"one": None}))
