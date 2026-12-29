"""Arithmetic properties and source selections. No target program is run."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
import json
from math import floor, trunc
import unittest

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.quotients import _images, _intervals, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _selection(view, file, expr):
    root = view.evaluator.root_of(file)
    assert not root.has_error
    start = root.start_byte + root.text.rindex(expr.encode())
    node = view.evaluator.exact_node(file, start, start + len(expr.encode()))
    resolver = TypedCalls(view.evaluator, unit_for=view._unit)
    flow = DataFlow(view.evaluator, resolver, view._unit)
    return flow, file, node, view._unit(enclosing(node), view.evaluator.language_of(file))


def _fact(file, source, expr, others=None):
    return describe(*_selection(Inspector({file: source, **(others or {})}), file, expr))


def _java(expr, args="", setup=""):
    source = f"class T {{ long f({args}) {{ {setup} return {expr}; }} }}"
    return _fact("T.java", source, expr)


def _rust(expr, args="x: i32", setup="", result="i32"):
    source = f"fn f({args}) -> {result} {{ {setup} {expr} }}"
    return _fact("f.rs", source, expr)


def _go(expr, args="x int8", setup="", result="int8"):
    source = f"package p\nfunc f({args}) {result} {{ {setup} return {expr} }}"
    return _fact("f.go", source, expr)


def _ranges(*pairs):
    return dict(intervals=[dict(lower=lo, upper=hi) for lo, hi in pairs])


def _values(value):
    return {v for lo, hi in value.spans for v in range(lo, hi + 1)}


class QuotientTests(unittest.TestCase):
    def known(self, row, quotient, remainder, fractional):
        self.assertTrue(row["complete"], row)
        self.assertFalse(row["reasons"])
        self.assertEqual(row["fractional"], fractional)
        self.assertEqual(row["zeroDivisor"], "none")
        for key, expected in (("quotient", quotient), ("remainder", remainder)):
            if not isinstance(expected, dict):
                expected = _ranges((expected, expected))
            self.assertEqual(row["numbers"][key], expected)
        self.assertTrue({"dividend", "operator", "divisor"} <= {s["role"] for s in row["evidence"]})

    def incomplete(self, row, zero="unknown", overflow="unknown"):
        self.assertFalse(row["complete"], row)
        self.assertTrue(row["reasons"])
        self.assertEqual(row["fractional"], "unknown")
        self.assertEqual(row["zeroDivisor"], zero)
        self.assertEqual(row["quotientOverflow"], overflow)
        self.assertFalse({"quotient", "remainder"} & row.get("numbers", {}).keys())

    def test_interval_images_against_exact_rationals(self):
        spans = [(a, b) for a in range(-9, 10) for b in range(a, 10)]
        groups = [(-5, -3), (-2, -1), (1, 1), (2, 6), (10, 11)]
        for (a, b), (c, d), rounding in product(spans, groups, (floor, trunc)):
            q, r = _images(_intervals([(a, b)]), _intervals([(c, d)]), rounding is floor)
            expected_q, expected_r = set(), set()
            for n, k in product(range(a, b + 1), range(c, d + 1)):
                result = rounding(Fraction(n, k))
                expected_q.add(result)
                expected_r.add(n - result * k)
            self.assertEqual((_values(q), _values(r)), (expected_q, expected_r), (a, b, c, d, rounding))

    def test_java_binary_promotion_and_wrap(self):
        self.known(_java("7 / -3"), -2, 1, "all")
        self.known(_java("-7 % -3"), 2, -1, "all")
        row = _java("-2147483648 / -1L")
        self.known(row, 2**31, 0, "none")
        self.assertEqual((row["type"], row["quotientOverflow"]), ("long", "none"))
        row = _java("(byte) -128 / (byte) -1")
        self.known(row, 128, 0, "none")
        self.assertEqual(row["type"], "int")
        for op in ("/", "%"):
            row = _java(f"-9223372036854775808L {op} -1")
            self.known(row, str(-(2**63)), 0, "none")
            self.assertEqual(row["quotientOverflow"], "all")
            self.assertEqual(row["behavior"]["quotientOverflow"], "wrap")

    def test_whole_primitive_domains(self):
        row = _java("n / -1", "int n")
        self.known(row, _ranges((-(2**31), 2**31 - 1)), 0, "none")
        self.assertEqual(row["quotientOverflow"], "some")
        row = _go("x % 3", "x uint64", result="uint64")
        self.known(row, _ranges((0, str((2**64 - 1) // 3))), _ranges((0, 2)), "some")
        row = _rust("x / 5u128", "x: u128", result="u128")
        self.known(row, _ranges((0, str((2**128 - 1) // 5))), _ranges((0, 4)), "some")
        self.assertEqual(json.loads(json.dumps(row)), row)

    def test_gaps_in_residues_and_choice_sets(self):
        row = _java("n % 8", "int n", "if (n < -10 || n > -7) return 0;")
        self.known(row, _ranges((-1, 0)), _ranges((-7, -7), (-2, 0)), "some")
        self.assertIn("guard", {s["role"] for s in row["evidence"]})
        row = _java("x / y", "boolean b", "int x = b ? -7 : 10; int y = b ? -2 : 4;")
        # The independent operand product conservatively includes both
        # infeasible pairings of values chosen by the same branch.
        self.known(row, _ranges((-5, -5), (-1, -1), (2, 3)), _ranges((-3, -3), (-1, 0), (2, 2)), "some")

    def test_zero_and_overflow_preserve_distinct_conditions(self):
        row = _java("x / y", "int x, int y", "if (y < -1 || y > 1) return 0;")
        self.incomplete(row, "some", "some")
        self.assertEqual(row["behavior"]["zeroDivisor"], "ArithmeticException")
        row = _rust("x % -1")
        self.incomplete(row, "none", "some")
        self.assertEqual(row["behavior"]["quotientOverflow"], "panic")
        self.incomplete(_rust("x / y", "y: i32",
                              "if y != -1 {return 0;} let x: i32 = -2147483648;"), "none", "all")
        row = _go("x / n", setup="var n int8 = 0;")
        self.incomplete(row, "all", "none")
        self.assertEqual(row["behavior"]["zeroDivisor"], "panic")
        row = _go("x % -1")
        self.known(row, _ranges((-128, 127)), 0, "none")
        self.assertEqual(row["quotientOverflow"], "some")

    def test_go_constants_and_runtime_values(self):
        self.known(_go("7 / -3", args=""), -2, 1, "all")
        self.incomplete(_go("x / 0"))
        self.incomplete(_go("int8(-128) / -1", args=""))
        self.incomplete(_go("x / 128"))
        self.known(_go("a % b", args="", setup="var a int8 = -128; var b int8 = -1;"),
                   -128, 0, "none")

    def test_python_floor_and_divisor_sign(self):
        for expr, q, r in (("-7 // 3", -3, 2), ("7 % -3", -3, -2), ("-7 // -3", 2, -1)):
            row = _fact("f.py", f"def f():\n    return {expr}\n", expr)
            self.known(row, q, r, "all")
            self.assertEqual((row["rounding"], row["remainderSign"]), ("floor", "divisor"))
        row = _fact("f.py", "def f():\n    return 0 % 0\n", "0 % 0")
        self.incomplete(row, "all", "none")
        self.assertEqual(row["behavior"]["zeroDivisor"], "ZeroDivisionError")
        for expr in ("7 / 2", "7.0 // 2", "'%s' % 3", "x // 3"):
            self.incomplete(_fact("f.py", f"def f(x: int):\n    return {expr}\n", expr))

    def test_type_uncertainty_and_mutations(self):
        self.incomplete(_rust("1 / 3", args=""))
        self.incomplete(_rust("x % 3", "x: usize", result="usize"))
        self.incomplete(_fact("f.rs", "type r#i8 = i32; fn f(x: i8) -> i8 {x / 3}", "x / 3"))
        text = "package p\nfunc f(x int8) int8 { return x / 3 }"
        self.incomplete(_fact("p/f.go", text, "x / 3", {"p/a.go": "package p\ntype int8 = int32"}))
        self.incomplete(_java("x++ / 3", "int x"))
        self.incomplete(_java("x / 2", "Integer x"))
        self.incomplete(_fact("f.py", "def f():\n    x = 1\n    x = 3\n    return x // 2\n", "x // 2"))
        self.incomplete(_fact("f.js", "function f(){ return 3 / 2; }", "3 / 2"))

    def test_bounds_and_divisor_budget(self):
        row = _java("n / d", "int n, int d", "if (d < 1 || d > 8) return 0;")
        self.known(row, _ranges((-(2**31), 2**31 - 1)), _ranges((-7, 7)), "some")
        row = _java("n / d", "int n, int d", "if (d < 1 || d > 9) return 0;")
        self.incomplete(row, "none", "none")
        self.assertIn("limit", row["reasons"][0])
        self.incomplete(_java("7 / " + "(" * 20 + "2" + ")" * 20))

    def test_numbers_are_separate_and_evidence_is_detached(self):
        source = "class T { int f(int 数) { if (数 < 4001 || 数 > 4003) return 0; return 数 / 2; } }"
        view = Inspector({"T.java": source})
        args = _selection(view, "T.java", "数 / 2")
        flow, file, node, unit = args
        lhs = node.child_by_field_name("left")
        prior = deepcopy(flow.describe("constraints", file, lhs, unit))
        row = describe(*args)
        self.known(row, _ranges((2000, 2001)), _ranges((0, 1)), "some")
        row.pop("numbers")
        encoded = json.dumps(row, ensure_ascii=False)
        for token in ("数", "4001", "4003", "2001"):
            self.assertNotIn(token, encoded)
        for item in row["evidence"]:
            item["byteOffset"].clear()
        self.assertEqual(prior, flow.describe("constraints", file, lhs, unit))
        updated = view.updated({file: source.replace("4003", "4001")})
        self.known(describe(*_selection(updated, file, "数 / 2")), 2000, 1, "all")
        self.known(describe(*args), _ranges((2000, 2001)), _ranges((0, 1)), "some")


if __name__ == "__main__":
    unittest.main()
