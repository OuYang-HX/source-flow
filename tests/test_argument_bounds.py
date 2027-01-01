"""Closed integer boxes for small, primitive drawing expressions."""
from copy import deepcopy
import json
import unittest

from jstring import Inspector, Request
from jstring.argument_bounds import _Projection
from jstring.decision_errors import Exhausted
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_inputs import CASCADE, check, source

MODE = dict(CASCADE, returns="locals", minParameter=-2, maxParameter=5, minAllowed=0, maxAllowed=10)
QUEUE = "argument-bounds"


def query(expr, before="", after="", **opts):
    raw = before + f"def stamp(x, y):\n    draw({expr})\n" + after
    start = raw.encode().index(b"draw(") + 5
    mode = dict(MODE, **opts)
    req = Request("sheet.py", start, start + len(expr.encode()), "argument_sources", mode)
    return Inspector({"sheet.py": raw}).decide(req).to_dict()


def result(reply):
    return reply["answer"]["facts"]["argument_sources"]


class ArgumentBounds(unittest.TestCase):
    def test_exact_extrema_without_assuming_a_dense_result(self):
        for expr, expected in (("x - x + 4", (4, 4, "within")),
                               ("x - y", (-7, 7, "extends")),
                               ("1 - 4 * (x + 2)", (-27, 1, "extends")),
                               ("x - 6", (-8, -1, "below")),
                               ("x * 0 + 13", (13, 13, "above")),
                               ("x * (y - y + 2)", (-4, 10, "extends"))):
            with self.subTest(expr=expr):
                reply = query(expr)
                self.assertEqual(reply["reason"], "solved", reply)
                facts = result(reply)
                b = facts["integerBounds"]
                self.assertEqual((b["minimum"], b["maximum"], b["relation"]), expected)
                self.assertEqual(facts["comparison"], "parameter-component")

    def test_joint_callers_and_nested_returns(self):
        pre = "def diff(a,b):\n    t = b - a\n    return t + 4\n"
        post = ("def pair(k):\n    stamp(k, k + 1)\n"
                "def one():\n    pair(7)\n"
                "def two():\n    pair(29)\n"
                "def other():\n    stamp(5, 6)\n")
        reply = query("diff(x, y)", pre, post)
        self.assertEqual(reply["reason"], "solved", reply)
        bounds = result(reply)["integerBounds"]
        self.assertEqual((bounds["minimum"], bounds["maximum"], bounds["callerCases"]), (5, 5, 3))

    def test_incomplete_queries_do_not_publish_partial_bounds(self):
        for expression in ["x * y", "x / 2", "0x10", "x | 4", "32767 + x - x", "True",
                           "x if y else 2", "foreign(x)", "y + 32768"]:
            with self.subTest(expression=expression):
                reply = query(expression)
                self.assertEqual(reply["reason"], "unsupported", reply)
                self.assertFalse(result(reply)["nodes"])
                self.assertEqual(result(reply)["integerBounds"]["relation"], "unknown")
                self.assertNotIn("minimum", result(reply)["integerBounds"])
        graph = _Projection({}, [dict(kind="parameter")], [0, 1])
        graph.budget = 0
        with self.assertRaises(Exhausted):
            graph.extrema()
        entries = [dict(invocation=k, to=1) for k in range(65)]
        graph = _Projection({}, [dict(kind="incoming-parameter", edges=entries)], [0, 1])
        with self.assertRaises(Exhausted):
            graph.extrema()

    def test_bad_contract(self):
        for opts in [dict(minParameter=True), dict(maxParameter=-3), dict(minAllowed=12),
                     dict(maxAllowed=32768), dict(returns="expressions"), dict(selection="text")]:
            self.assertEqual(query("x", **opts)["reason"], "invalid_input")

    def test_review_filters_only_the_question_asked(self):
        for expr, selected in [("scale - scale + 1", 0), ("scale * 2", 1), ("scale * scale", 1)]:
            report = check(source(expr), MODE)
            original = deepcopy(report)
            page = json.loads(context_json(report, queue=QUEUE))
            self.assertEqual(page["queue"]["selected"], selected, page)
            self.assertEqual(len(page["items"]), selected)
            self.assertEqual(report, original)
            b = report["items"][0]["after"]["facts"]["argument_sources"]["integerBounds"]
            self.assertFalse({"minimum", "maximum", "parameter", "allowed"}.intersection(b))
            self.assertEqual(len(select(report, "argument-inputs")[0]), 1)
            if not selected:
                b["callerCases"] = 0
                self.assertEqual(len(select(report, QUEUE)[0]), 1)
        changed = check(source("2"), MODE, old=source("scale - 2"), paired=True)
        self.assertTrue(select(changed, QUEUE)[0])
        self.assertTrue(select(check(source("4"), CASCADE), QUEUE)[0])
