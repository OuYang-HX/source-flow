"""The requested tree gets its own budget. No other language assumption changes."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.decision_errors import is_strict
from jstring.number_bits import NumberBitsContract, describe_subtree
from tests.test_number_expression import EXPRESSION, sample

OPTION = dict(EXPRESSION, budget="subtree")


def task(source, ext="js"):
    view, span = sample(source, ext)
    return view, Request(*span, "number_bits", OPTION)


class NumberSubtree(TestCase):
    def test_large_siblings_and_leading_bytes(self):
        for ext in ("js", "ts", "tsx"):
            for extra in ("mark(3);\n" * 2300, "/*" + "青" * 89000 + "*/"):
                for text in (extra+"paint(@8<<2@);", "paint(@8<<2@);"+extra):
                    with self.subTest(ext=ext, size=len(text)):
                        view, r = task(text, ext)
                        old = replace(r, contract=EXPRESSION)
                        before, after, again = view.decide_many([old, r, old])
                        self.assertEqual(before, again)
                        self.assertEqual(before.reason, Reason.EXHAUSTED)
                        self.assertEqual(after.reason, Reason.SOLVED)
                        fact = after.answer["facts"][r.fact]
                        self.assertEqual(fact["value"], 32)
                        self.assertEqual(fact["comparison"]["effect"], "preserved")
                        self.assertTrue(all(r.start <= item["byteOffset"]["start"] <
                                            item["byteOffset"]["end"] <= r.end for item in fact["evidence"]))

    def test_same_expression_same_evidence(self):
        for expr in ("1>>>0", "((-1>>32) << 2)", "1 | 5", "9^(2+3)", "0x80&4", "~3", "7+1", "6.5 & 3",
                     "10n & 7n", "n^1", "convert() | 2", "2 << -2", "3*-0 | 1", "0.1&1"):
            with self.subTest(expr=expr):
                view, req = task(f"paint(@{expr}@);")
                self.assertEqual(view.decide(req), view.decide(replace(req, contract=EXPRESSION)))

    def test_no_flow_or_statement_scope_required(self):
        view, r = task("function fold(x){ let a=x; return pick(@(1|2) ^ 7@); }")
        with patch.object(Inspector, "_ensure_flow", side_effect=AssertionError("built flow")), \
             patch.object(view, "_unit", side_effect=AssertionError("entered enclosing function")), \
             patch("jstring.number_bits.enclosing", side_effect=AssertionError("queried a function")):
            decision = view.decide(r)
        self.assertEqual(decision.reason, Reason.SOLVED)
        self.assertEqual(decision.answer["facts"][r.fact]["value"], 4)

    def test_invalid_file_or_contract(self):
        view, req = task("const = ; paint(@7 | 5@);")
        self.assertEqual(view.decide(req).reason, Reason.INVALID_SOURCE)
        view, req = task("paint(@7 | 5@);")
        for contract in (dict(OPTION, budget=True), dict(OPTION, budget="all"),
                         dict(OPTION, other=1), {"budget": "subtree", "required": OPTION["required"]}):
            self.assertEqual(view.decide(replace(req, contract=contract)).reason, Reason.INVALID_INPUT)
        other, _ = task("paint(@1 | 4@);")
        node = other.evaluator.exact_node(req.file, req.start, req.end)
        reply = describe_subtree(view.evaluator, req.file, node,
                                 contract=NumberBitsContract(req.file, node, scope="expression"))
        self.assertFalse(reply["complete"] or reply["evidence"])

    def test_caps_apply_within_the_selection(self):
        expressions = ("1/*" + "c"*262145 + "*/ | 2", "|".join("1" for _ in range(1100)),
                       "~"*17 + "5", "9"*81 + " | 4", "("*26 + "~2" + ")"*26)
        for i, expr in enumerate(expressions):
            with self.subTest(group=i):
                view, req = task(f"paint(@{expr}@);")
                decision = view.decide(req)
                self.assertEqual(decision.reason, Reason.EXHAUSTED)
                self.assertIsNone(decision.answer)
                self.assertTrue(decision.diagnostics)

    def test_no_new_binding_or_write_semantics(self):
        for term in ("n | 4", "n |= 4", "n++ | 4", "f(2) & 1", "-0 ^ 4"):
            with self.subTest(term=term):
                view, req = task(f"let n = 2; paint(@{term}@);")
                self.assertEqual(view.decide(req).reason, Reason.UNSUPPORTED)

    def test_unexpected_solver_errors_propagate(self):
        view, r = task("paint(@4>>2@);")
        issue = ValueError("inside arithmetic")
        with patch("jstring.number_bits._operation", side_effect=issue):
            with self.assertRaises(ValueError) as caught:
                view.decide(r)
        self.assertIs(caught.exception, issue)
        self.assertFalse(is_strict())
