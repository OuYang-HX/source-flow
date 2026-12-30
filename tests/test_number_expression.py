"""Synthetic paint expressions. Source strings remain inert."""
from importlib.util import find_spec
import unittest

from unittest.mock import patch

from jstring import Inspector, Reason, Request


DEFAULT = {"required": "mathematical-integer"}
EXPRESSION = dict(DEFAULT, scope="expression")


def sample(marked, ext="js"):
    left, expr, right = marked.split("@")
    file = "paint." + ext
    view = Inspector({file: left + expr + right})
    return view, (file, len(left.encode()), len((left + expr).encode()))


def query(view, span, contract=EXPRESSION):
    return view.assess(*span, fact="number_bits", contract=contract)["facts"]["number_bits"]


class NumberExpressionTests(unittest.TestCase):
    def test_conditional_selection(self):
        for ext in ("js", "ts", "tsx"):
            view, span = sample("/*蓝*/ brush(); if (false) paint(@(3 * 2 + 1) << 32@);", ext)
            flow = view._ensure_flow()
            answer = query(view, span)
            self.assertFalse(hasattr(flow, "_number_bits_cache"))
            self.assertTrue(answer["complete"], answer)
            self.assertEqual((answer["value"], answer["mathValue"]), (7, "30064771072"))
            self.assertEqual(answer["comparison"]["effect"], "changed")
            self.assertIsNone(answer["storedValue"])
            self.assertEqual(answer["operations"][0]["effectiveCount"], 0)
            self.assertIn("no assumption of entry", " ".join(answer["assumptions"]))
            self.assertEqual({e["role"] for e in answer["evidence"]}, {"literal", "operator"})
            answer["operations"].clear()
            self.assertEqual(len(query(view, span)["operations"]), 1)
            self.assertFalse(query(view, span, DEFAULT)["complete"])

    def test_small_expression_in_long_unit(self):
        view, span = sample("paint(1);\n" * 360 + "ink(@0x11 & 7@);")
        result = query(view, span)
        self.assertEqual(result["value"], 1)
        self.assertTrue(all(span[1] <= r["byteOffset"]["start"] < r["byteOffset"]["end"] <= span[2]
                            for r in result["evidence"]))
        self.assertFalse(query(view, span, DEFAULT)["complete"])

    def test_prefix_isolation(self):
        view, span = sample("function ink(){let x = 3; return @x | 4@;}")
        before = query(view, span, DEFAULT)
        self.assertEqual(before["value"], 7)
        self.assertFalse(query(view, span)["complete"])
        self.assertEqual(query(view, span, DEFAULT), before)
        self.assertEqual(query(*sample("function ink(){return; paint(@~(-2)@);}"))["value"], 1)

    def test_open(self):
        for expr in ("x | 1", "paint() & 1", "x |= 4", "(x++) << 1", "(x = 2) | 1",
                     "3 + 2", "1n | 2n", "1.5 | 2", "1e400 | 1", "0.1 | 1", "-0 | 2",
                     "9007199254740991 + 1 | 0", "077 | 0", "~" * 17 + "2", "(" * 25 + "~1" + ")" * 25):
            with self.subTest(expr=expr):
                answer = query(*sample("paint(@" + expr + "@);"))
                self.assertFalse(answer["complete"], answer)
                self.assertTrue(answer["reasons"])
                self.assertEqual(answer["operations"], [])

    def test_contract_and_span(self):
        view, (file, start, end) = sample("paint(@3 >>> 1@);")
        span = file, start, end - 1
        self.assertFalse(query(view, span)["complete"])
        for obj in ({"scope": "expression"}, dict(DEFAULT, scope=None), dict(DEFAULT, scope="prefix"),
                    dict(EXPRESSION, extra=1), dict(EXPRESSION, required="integer")):
            with self.assertRaises(ValueError):
                query(view, span, obj)

    @unittest.skipUnless(find_spec("tree_sitter_arkts"), "ArkTS grammar unavailable")
    def test_arkts(self):
        view, span = sample("function ink(): number { return @1 << 2@; }", "ets")
        self.assertEqual(query(view, span, DEFAULT)["value"], 4)
        self.assertFalse(query(view, span)["complete"])

    def test_limits(self):
        term = "1"
        for _ in range(6):
            term = f"({term} + {term})"
        for source in ("paint(@~" + term + "@);", " " * 262144 + "paint(@~1@);"):
            answer = query(*sample(source))
            self.assertFalse(answer["complete"])
            self.assertEqual(answer["evidence"], [])
        self.assertEqual(len(query(*sample("paint(@" + "~" * 16 + "1@);"))["operations"]), 16)


class NumberDecisionTests(unittest.TestCase):
    def test_expression_failures_and_legacy_answers(self):
        term = "1"
        for _ in range(6):
            term = f"({term} + {term})"
        for reason, examples in (
            (Reason.UNSUPPORTED, ["x | 1", "3 + 2", "1n | 1n", "077 | 0", "0.1 | 2", "paint() ^ 4"]),
            (Reason.EXHAUSTED, ["~" * 17 + "2", "(" * 25 + "~1" + ")" * 25,
                                "1" * 81 + " | 0", "~" + term, "~" + term.replace("1", "(1+1+1)")]),
        ):
            for expr in examples:
                with self.subTest(expr=expr):
                    view, span = sample("paint(@" + expr + "@);")
                    before = query(view, span)
                    self.assertFalse(before["complete"])
                    self.assertTrue(before["reasons"])
                    decision = view.decide(Request(*span, "number_bits", EXPRESSION))
                    self.assertEqual(decision.reason, reason)
                    self.assertEqual(decision.diagnostics, tuple(before["reasons"]))
                    self.assertEqual(query(view, span), before)

    def test_source_limits(self):
        for prefix in (" " * 262144, "1;\n" * 2800):
            view, span = sample(prefix + "paint(@~1@);")
            self.assertFalse(query(view, span)["complete"])
            self.assertEqual(view.decide(Request(*span, "number_bits", EXPRESSION)).reason,
                             Reason.EXHAUSTED)

    def test_mixed_batch_and_prefix(self):
        file = "colors.js"
        source = "function ink(){let x=3; return x | 4;} paint(2 << 3); paint(" + "~" * 17 + "1);"
        view = Inspector({file: source, "bad.js": "paint(;"})

        def req(expr, contract=EXPRESSION):
            start = source.index(expr)
            return Request(file, start, start + len(expr), "number_bits", contract)

        rows = [req("x | 4", DEFAULT), req("x | 4"), req("2 << 3"), req("2 << 3", DEFAULT),
                req("~" * 17 + "1"), Request("bad.js", 0, 5, "number_bits", EXPRESSION),
                req("2 << 3", None), req("x | 4", None)]
        results = view.decide_many(rows)
        self.assertEqual([d.reason for d in results],
                         [Reason.SOLVED, Reason.UNSUPPORTED, Reason.SOLVED, Reason.INDETERMINATE,
                          Reason.EXHAUSTED, Reason.INVALID_SOURCE, Reason.INDETERMINATE, Reason.SOLVED])
        self.assertEqual(results, view.decide_many(reversed(rows))[::-1])
        self.assertEqual(results, [view.decide(r) for r in rows])
        self.assertEqual(results[-1].answer, view.at(file, rows[-1].start, rows[-1].end, facts="number_bits"))

    def test_unexpected_errors_escape(self):
        view, span = sample("paint(@1 | 2@);")
        req = Request(*span, "number_bits", EXPRESSION)
        for exc in (ValueError("injected"), ArithmeticError("injected")):
            with patch("jstring.number_bits._operation", side_effect=exc) as operation:
                with self.assertRaises(type(exc)) as caught:
                    view.decide(req)
                self.assertIs(caught.exception, exc)
                operation.assert_called_once()
                self.assertFalse(query(view, span)["complete"])
        with patch("jstring.number_bits._operation", side_effect=RecursionError):
            self.assertEqual(view.decide(req).reason, Reason.EXHAUSTED)
            self.assertFalse(query(view, span)["complete"])
        self.assertEqual(view.decide(req).reason, Reason.SOLVED)
