"""Finite board assertions keep row identity, short circuits and work limits."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.constant_members import MemberScalars


def decide(body, budget=32768):
    source = ("class Board { void draw(boolean a,boolean b,boolean c,boolean d,boolean e){"
              + body + "}}")
    start = source.index("assert")
    item = Request("Board.java", start, source.index(";", start) + 1, "finite_assertions")

    def limited(file, unit, flow, **kwargs):
        return MemberScalars(file, unit, flow, budget=min(budget, kwargs["budget"]))

    with patch("jstring.finite_assertions.MemberScalars", limited):
        return Inspector({item.file: source}).decide(item)


class MemberRows(TestCase):
    def test_work_boundary(self):
        body = "int n = a ? 2 : 4; assert n * n + 1 > 6;"
        # Measured against the ordinary evaluator, including both modes.
        answer = decide(body, 1239)
        self.assertEqual(answer.reason.value, "solved")
        self.assertEqual(answer, decide(body))
        fact = answer.answer["facts"]["finite_assertions"]
        self.assertEqual(fact["enabled"]["failureRows"], list(range(1, 32, 2)))
        self.assertEqual(fact["disabled"]["checked"], 0)
        short = decide(body, 1238)
        self.assertEqual(short.reason.value, "exhausted")
        self.assertEqual(short.diagnostics, ("finite condition work limit exceeded",))

    def test_guarded_observation(self):
        prefix = 'String s = a ? "A" : null; assert '
        for condition in ("!a || s.length() == 1", "a && s.length() == 1"):
            self.assertEqual(decide(prefix + condition + ";").reason.value, "solved")
        result = decide(prefix + "a || s.length() == 1;")
        self.assertEqual(result.reason.value, "unsupported")
        self.assertEqual(result.diagnostics, ("receiver may be null or not a String",))
