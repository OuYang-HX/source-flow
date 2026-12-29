"""Selected expressions over arithmetic examples. Never execute target code."""
from copy import deepcopy
from itertools import product
import json
import unittest

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.shifts import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _selection(view, file, expr):
    root = view.evaluator.root_of(file)
    assert not root.has_error
    start = root.start_byte + root.text.rindex(expr.encode())
    node = view.evaluator.exact_node(file, start, start + len(expr.encode()))
    resolver = TypedCalls(view.evaluator, unit_for=view._unit)
    flow = DataFlow(view.evaluator, resolver, view._unit)
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    return flow, file, node, unit


def _fact(file, source, expr, others=None):
    view = Inspector({file: source, **(others or {})})
    return describe(*_selection(view, file, expr))


def _java(expr, setup="", args=""):
    return _fact("T.java", f"class T {{ long f({args}) {{ {setup} return {expr}; }} }}", expr)


def _go(expr, setup="", args="x uint8", result="uint8"):
    text = f"package p\nfunc f({args}) {result} {{ {setup} return {expr} }}"
    return _fact("f.go", text, expr)


def _rust(expr, setup="", args="x: u8", result="u8"):
    text = f"fn f({args}) -> {result} {{ {setup} {expr} }}"
    return _fact("f.rs", text, expr)


def _interval(a, b):
    return dict(intervals=[dict(lower=a, upper=b)])


class ShiftTests(unittest.TestCase):
    def known(self, row, bits, outside, count):
        self.assertTrue(row["complete"], row)
        self.assertEqual(row["reasons"], [])
        self.assertEqual(row["operand"]["bits"], bits)
        self.assertEqual(row["count"], {"values": count} if isinstance(count, list) else count)
        self.assertEqual(row["outside"], outside)
        self.assertTrue({"operand", "count", "operator"} <= {e["role"] for e in row["evidence"]})

    def unknown(self, row):
        self.assertFalse(row["complete"], row)
        self.assertTrue(row["reasons"])
        self.assertNotIn("effectiveCount", row)
        for key in ("negative", "atLeastWidth", "outside"):
            self.assertEqual(row[key], "unknown")

    def test_java_left_promotion_is_independent_of_count_and_destination(self):
        for arg in ("byte", "short", "char", "int"):
            row = _java("x >>> 32L", args=f"{arg} x")
            self.known(row, 32, "all", [32])
            self.assertEqual(row["operand"]["type"], "int")
            self.assertEqual(row["effectiveCount"], {"values": [0]})
        self.known(_java("1L << 32"), 64, "none", [32])
        self.known(_java("x >> 32", "x += 1;", "long x"), 64, "none", [32])
        self.known(_java("(long) x << (byte) 255", args="int x"), 64, "all", [-1])
        self.known(_java("x << 40", "var x = 3L;"), 64, "none", [40])
        self.known(_java("1 << 0xffff_ffff"), 32, "all", [-1])

    def test_java_finite_union_and_extreme_counts(self):
        row = _java("1 >> k", "int k = b ? 40 : -1;", "boolean b")
        self.known(row, 32, "all", [-1, 40])
        self.assertEqual((row["negative"], row["atLeastWidth"]), ("some", "some"))
        self.assertEqual(row["effectiveCount"], {"values": [8, 31]})
        row = _java("1 << k", args="long k")
        self.known(row, 32, "some", _interval(str(-(2**63)), str(2**63 - 1)))
        self.assertEqual(row["effectiveCount"], _interval(0, 31))
        row = _java("1L >> -9223372036854775808L")
        self.known(row, 64, "all", [str(-(2**63))])
        self.assertEqual(row["effectiveCount"], {"values": [0]})

    def test_java_guard_images_by_pointwise_enumeration(self):
        for width, low, size in product((32, 64), (-130, -64, -1, 0, 30, 63, 128), (2, 31, 33, 65)):
            with self.subTest(width=width, low=low, size=size):
                high = low + size - 1
                typ = "long" if width == 64 else "int"
                row = _java("x << n", f"if (n < {low} || n > {high}) return 0;", f"{typ} x, int n")
                self.assertTrue(row["complete"], row)
                self.assertIn("guard", {s["role"] for s in row["evidence"]})
                image = {i for span in row["effectiveCount"]["intervals"]
                         for i in range(span["lower"], span["upper"] + 1)}
                self.assertEqual(image, {n & (width - 1) for n in range(low, high + 1)})

    def test_java_guard_then_assignment(self):
        body = "if (n < 0 || n >= 32) return 0; n = 36;"
        self.known(_java("1 >> n", body, "int n"), 32, "all", [36])
        self.known(_java("1 >> n", "if (n >= 0) return 0;", "int n"), 32, "all",
                   _interval(-(2**31), -1))

    def test_go_defined_large_count_and_runtime_panic(self):
        row = _go("x >> n", "var n int = -1;")
        self.known(row, 8, "all", [-1])
        self.assertEqual(row["behavior"], dict(negative="panic", atLeastWidth="defined"))
        self.assertNotIn("effectiveCount", row)
        row = _go("x << 64")
        self.known(row, 8, "all", [64])
        self.assertEqual(row["effectiveCount"], row["count"])
        row = _go("x >> k", "if k < 7 || k > 10 {return 0};", "x uint8, k int")
        self.known(row, 8, "some", _interval(7, 10))
        self.assertIn("guard", {s["role"] for s in row["evidence"]})
        self.known(_go("x >> n", args="x uint8, n uint64"), 8, "some", _interval(0, str(2**64 - 1)))
        self.unknown(_go("x << -1"))
        self.unknown(_go("x >> k", "const k = -1;"))
        self.unknown(_go("x >> 4294967296"))
        self.unknown(_go("uint8(1) << 8"))

    def test_platform_width_and_shadowed_names(self):
        self.unknown(_go("x << 32", args="x int", result="int"))
        self.unknown(_go("x >> n", args="x uint8, n int"))
        self.unknown(_go("x >> n", "if n < 0 {return 0};", "x uint8, n int"))
        src = "package p\nfunc f(x uint8) uint8 { return x >> 31 }"
        self.unknown(_fact("p/f.go", src, "x >> 31", {"p/other.go": "package p\ntype uint8 = int64"}))
        self.unknown(_rust("x << 16", args="x: usize", result="usize"))
        for prefix in ("type u8 = u32;", "type r#u8 = u16;", "use other::u8;"):
            self.unknown(_fact("f.rs", prefix + " fn f(x: u8) -> u8 { x << 8 }", "x << 8"))

    def test_rust_overflow_is_not_a_claim_about_build_flags(self):
        row = _rust("x >> n", "if n < -3 || n > -1 {return 0;}", "x: u8, n: i32")
        self.known(row, 8, "all", _interval(-3, -1))
        self.assertEqual(row["behavior"], dict(negative="overflow", atLeastWidth="overflow"))
        self.assertNotIn("effectiveCount", row)
        self.assertIn("guard", {s["role"] for s in row["evidence"]})
        row = _rust("3u16 << n", args="n: u128", result="u16")
        self.known(row, 16, "some", _interval(0, str(2**128 - 1)))
        self.assertNotIn("effectiveCount", row)
        self.assertEqual(json.loads(json.dumps(row)), row)
        self.known(_rust("x << 7i16"), 8, "none", [7])
        self.unknown(_rust("1 << 7"))
        self.unknown(_rust("x >> k", "let k = 7;"))

    def test_ecmascript_numeric_subset(self):
        for ext in ("js", "ts", "tsx", "ets"):
            arg = "" if ext == "js" else ": number"
            expr = "x >>> 4294967299"
            body = f"function f(){arg} {{ const x{arg} = 3; return {expr}; }}"
            row = _fact("f." + ext, body, expr)
            self.known(row, 32, "all", [4294967299])
            self.assertEqual(row["effectiveCount"], {"values": [3]})
            self.assertEqual(row["behavior"], dict(negative="mask", atLeastWidth="mask"))
            self.unknown(_fact("f." + ext, f"function f(x{arg}){arg} {{ return x << 1; }}", "x << 1"))
        for expr in ("1n >> -2n", "1n << 4", "1 << 1.5", "1 << '3'", "1 << 9007199254740993"):
            self.unknown(_fact("f.js", f"function f() {{ return {expr}; }}", expr))
        self.unknown(_fact("f.js", "function f() { let x = 1; x++; return x >> 1; }", "x >> 1"))

    def test_python_integer_has_no_fixed_bound(self):
        row = _fact("f.py", "def f():\n    x = 3\n    return x << (32 + 48)\n", "x << (32 + 48)")
        self.known(row, None, "none", [80])
        self.assertEqual(row["effectiveCount"], {"values": [80]})
        row = _fact("f.py", "def f():\n    return 3 >> -1\n", "3 >> -1")
        self.known(row, None, "all", [-1])
        self.assertEqual(row["behavior"], dict(negative="ValueError", atLeastWidth="unbounded"))
        self.assertNotIn("effectiveCount", row)
        self.unknown(_fact("f.py", "def f(x: int):\n    return x << 5\n", "x << 5"))
        self.unknown(_fact("f.py", "def f():\n    x = 1\n    x = 4\n    return x << 1\n", "x << 1"))

    def test_unsupported_selection_and_limits(self):
        self.unknown(_fact("f.c", "int f(int x) { return x >> 32; }", "x >> 32"))
        self.unknown(_fact("f.cpp", "long f(long x) { return x << 32; }", "x << 32"))
        self.unknown(_java("x + 1", args="int x"))
        self.unknown(_java("x << n++", args="int x, int n"))
        self.unknown(_java("1 << " + "(" * 20 + "2" + ")" * 20))
        self.unknown(_java("x << 1", args="Integer x"))
        self.unknown(_go("x << n18", "var n0 int = 1; " + "".join(
            f"var n{i+1} int = n{i}; " for i in range(18))))

    def test_snapshot_evidence_and_state_are_independent(self):
        text = "class T { int f(int 数) { if (数 < 30 || 数 > 33) return 0; return 1 << 数; } }"
        view = Inspector({"T.java": text})
        args = _selection(view, "T.java", "1 << 数")
        flow, file, node, unit = args
        rhs = node.child_by_field_name("right")
        before = deepcopy(flow.describe("constraints", file, rhs, unit))
        row = describe(*args)
        self.known(row, 32, "some", _interval(30, 33))
        self.assertNotIn("数", json.dumps(row, ensure_ascii=False))
        offset = next(s["byteOffset"] for s in row["evidence"] if s["role"] == "count")
        self.assertEqual(offset, dict(start=rhs.start_byte, end=rhs.end_byte))
        for step in row["evidence"]:
            step["byteOffset"].clear()
        self.assertEqual(before, flow.describe("constraints", file, rhs, unit))
        edited = view.updated({file: text.replace("33", "31")})
        self.known(describe(*_selection(edited, file, "1 << 数")), 32, "none", _interval(30, 31))
        self.known(describe(*args), 32, "some", _interval(30, 33))


if __name__ == "__main__":
    unittest.main()
