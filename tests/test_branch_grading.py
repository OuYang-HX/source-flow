"""Inert drawing-board examples. No registered inputs are used."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from jstring.decision_errors import Exhausted

from evaluation.quality.branch_grading import LOCAL, FINITE, _pair, validate
from jstring import Inspector, Request

FILE = "Canvas.java"


def board(body):
    source = ("class Canvas { void draw(boolean ink) { " + body + " } }").encode()
    point = [source.index(b"assert"), source.index(b";", source.index(b"assert")) + 1]
    view = Inspector({FILE: source})
    return (*(view.decide(Request(FILE, *point, fact=name)).to_dict() for name in (LOCAL, FINITE)),
            point, FILE)


class BranchGrading(unittest.TestCase):
    def test_second_visit(self):
        pair = board("for (int x = 0; x < 3; x++) { assert ink || x == 0; }")
        self.assertEqual(_pair(*pair), ("unknown", "retain", "retain"))
        report = pair[1]["answer"]["facts"][FINITE]
        self.assertEqual(report["enabled"]["visitCounts"], [2, 3])
        self.assertEqual(report["disabled"]["visitCounts"], [3, 3])
        for mode, key, value in [
            ("enabled", "laterFailureWitness", None), ("enabled", "failureRows", [1]),
            ("enabled", "anyVisitFails", False), ("enabled", "totalVisits", 0),
            ("disabled", "failureRows", [0]), ("disabled", "visitCounts", [4, 2]),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                altered = deepcopy(pair)
                altered[1]["answer"]["facts"][FINITE][mode][key] = value
                _pair(*altered)

    def test_first_stop(self):
        pair = board("assert ink;")
        self.assertEqual(_pair(*pair), ("retain",) * 3)
        report = pair[1]["answer"]["facts"][FINITE]["enabled"]
        report.update(failureRows=[], anyVisitFails=False, failingInputs=0)
        with self.assertRaises(ValueError):
            _pair(*pair)

    def test_conflicting_partition(self):
        pair = board("assert ink;")
        rows = pair[0]["answer"]["facts"][LOCAL]["enabled"]["rows"]
        rows["passed"], rows["stopped"] = rows["stopped"], rows["passed"]
        with self.assertRaises(ValueError):
            _pair(*pair)

    def test_unknown(self):
        with patch("jstring.finite_assertions.prepare", side_effect=Exhausted("step limit")):
            local, other, point, file = board("assert ink || !ink;")
        self.assertEqual(_pair(local, other, point, file), ("exclude", "unknown", "exclude"))
        other["answer"]["facts"][FINITE]["disabled"]["failureRows"] = []
        with self.assertRaises(ValueError):
            validate(other, FINITE, point, file)
