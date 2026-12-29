"""Pure arithmetic and source-only probes for selected explicit casts."""
import json
from itertools import product
import unittest

from jstring import Inspector


def _span(text, expr):
    start = text.encode().rindex(expr.encode())
    return start, start + len(expr.encode())


def _fact(file, text, expr, others=None):
    view = Inspector({file: text, **(others or {})})
    return view.at(file, *_span(text, expr), facts="conversions")["facts"]["conversions"]


def _java(expr, setup="", params="", result="int"):
    text = f"class T {{ {result} convert({params}) {{ {setup} return {expr}; }} }}"
    return _fact("T.java", text, expr)


def _go(expr, setup="", result="int8"):
    text = f"package p\nfunc f() {result} {{ {setup} return {expr} }}"
    return _fact("f.go", text, expr)


def _rust(expr, setup="", result="u8"):
    return _fact("f.rs", f"fn f() -> {result} {{ {setup} {expr} }}", expr)


def _ranges(*pairs):
    return {"intervals": [{"lower": a, "upper": b} for a, b in pairs]}


class ConversionTests(unittest.TestCase):
    def known(self, fact, before, after, verdict):
        self.assertTrue(fact["complete"], fact)
        self.assertFalse(fact["reasons"])
        self.assertEqual(fact["input"], before if isinstance(before, dict) else {"values": before})
        self.assertEqual(fact["output"], after if isinstance(after, dict) else {"values": after})
        self.assertEqual(fact["preservation"], verdict)
        self.assertTrue({"operand", "target"} <= {step["role"] for step in fact["evidence"]})

    def unknown(self, fact):
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["reasons"])
        self.assertEqual(fact["preservation"], "unknown")
        self.assertNotIn("output", fact)

    def test_java_nested_conversion_observes_immediate_operand(self):
        fact = _java("(int) (byte) 255")
        self.known(fact, [-1], [-1], "all")
        self.assertEqual(fact["source"]["name"], "byte")
        self.known(_java("(byte) 255"), [255], [-1], "none")
        self.known(_java("(short) (char) -1"), [65535], [-1], "none")
        self.known(_java("(int) (char) -1"), [65535], [65535], "all")
        self.known(_java("(long) (byte) 128", result="long"), [-128], [-128], "all")
        self.known(_java("(char) -1"), [-1], [65535], "none")

    def test_java_literals_and_checked_arithmetic(self):
        self.known(_java("(int) 0xffff_ffffL"), [4294967295], [-1], "none")
        self.known(_java("(int) 0xffff_ffff"), [-1], [-1], "all")
        self.known(_java("(int) -9223372036854775808L"), ["-9223372036854775808"], [0], "none")
        self.known(_java("(int) '界'"), [ord("界")], [ord("界")], "all")
        self.known(_java("(byte) (x * 2 + 1)", "short x = 128;"), [257], [1], "none")
        self.unknown(_java("(byte) (2147483647 + 1)"))
        self.unknown(_java("(int) 2147483648"))

    def test_finite_sets_compare_each_input_even_when_outputs_coincide(self):
        fact = _java("(byte) x", "int x = choose ? 256 : 0;", "boolean choose")
        self.known(fact, [0, 256], [0], "some")
        self.assertIn("guard", {step["role"] for step in fact["evidence"]})
        self.known(_java("(byte) (b ? 255 : -257)", params="boolean b"), [-257, 255], [-1], "none")
        self.known(_java("(byte) x", "int x = 1; x += 255;"), [256], [0], "none")
        self.known(_java("(int) x", "var x = (byte) 129;"), [-127], [-127], "all")

    def test_java_guard_intersects_parameter_domain(self):
        fact = _java("(byte) x", "if (x < 126 || x > 130) return 0;", "int x")
        self.known(fact, _ranges((126, 130)), _ranges((-128, -126), (126, 127)), "some")
        self.assertIn("guard", {item["role"] for item in fact["evidence"]})
        self.known(_java("(char) x", "if (x >= 0) return 0;", "int x"),
                   _ranges((-2147483648, -1)), _ranges((0, 65535)), "none")
        self.known(_java("(char) x", params="byte x"),
                   _ranges((-128, 127)), _ranges((0, 127), (65408, 65535)), "some")

    def test_interval_images_against_independent_byte_enumeration(self):
        for low, length in product((-513, -257, -129, -128, -1, 0, 127, 128, 255, 256), (2, 17, 255, 256, 257)):
            high = low + length - 1
            with self.subTest(low=low, high=high):
                fact = _java("(byte) x", f"if (x < {low} || x > {high}) return 0;", "int x")
                self.assertTrue(fact["complete"], fact)
                observed = {x for run in fact["output"]["intervals"]
                            for x in range(run["lower"], run["upper"] + 1)}
                expected = {int.from_bytes(x.to_bytes(4, "little", signed=True)[:1], "little", signed=True)
                            for x in range(low, high + 1)}
                self.assertEqual(observed, expected)

    def test_rust_sign_extension_and_json_exactness(self):
        self.known(_rust("(-1i8) as u128", result="u128"), [-1], [str(2**128 - 1)], "none")
        fact = _fact("f.rs", "fn f(x: i8) -> u16 { x as u16 }", "x as u16")
        self.known(fact, _ranges((-128, 127)), _ranges((0, 127), (65408, 65535)), "some")
        self.known(_rust("255u8 as i8 as u8"), [-1], [255], "none")
        self.known(_rust("x as u8", "let x: u64 = 0xffff_ffff_ffff_ffff;"), [str(2**64 - 1)], [255], "none")
        fact = _rust("(-128i8) as i128", result="i128")
        self.known(fact, [-128], [-128], "all")
        self.assertEqual(fact["target"]["lower"], str(-(2**127)))
        self.assertEqual(fact, json.loads(json.dumps(fact)))

    def test_rust_uncertain_names_and_widths(self):
        for text in (
            "type u8 = u32; fn f(x: i32) -> u8 { x as u8 }",
            "type r#u8 = u32; fn f(x: i32) -> u8 { x as u8 }",
            "fn f(x: i32) -> u32 { type u8 = u32; x as u8 }",
            "use other::u8; fn f(x: i32) -> u8 { x as u8 }",
            "fn f(x: usize) -> u8 { x as u8 }",
            "fn f(x: f64) -> u8 { x as u8 }",
        ):
            self.unknown(_fact("f.rs", text, "x as u8"))
        self.unknown(_rust("(x + 1) as i32", "let x = 255; let _n: u8 = x;", "i32"))
        self.unknown(_rust("(x + 1) as i32", "let x: u8 = 255;", "i32"))
        self.unknown(_rust("x as u8", "let mut x: i16 = 1; x = 2;"))
        self.unknown(_rust("1i32 as usize", result="usize"))

    def test_go_constants_and_non_constants_have_different_rules(self):
        self.known(_go("int8(127)"), [127], [127], "all")
        self.unknown(_go("int8(128)"))
        self.unknown(_go("int8(uint16(255))"))
        self.unknown(_go("int8(x)", "const x uint16 = 255;"))
        self.known(_go("int8(x)", "var x uint16 = 255;"), [255], [-1], "none")
        self.known(_go("byte(x)", "x := -1;", "byte"), [-1], [255], "none")
        self.known(_go("rune(x)", "var x uint32 = 4294967295;", "rune"), [4294967295], [-1], "none")
        self.unknown(_go("int(1)", result="int"))

    def test_go_package_and_local_shadowing(self):
        expr = "uint8(x)"
        text = "package p\nfunc f(x int32) uint8 { return uint8(x) }"
        for other in (
            "package p\ntype uint8 = uint16",
            "package p\nvar (\n uint8 = func(n int32) int32 { return n }\n)",
        ):
            self.unknown(_fact("p/f.go", text, expr, {"p/a.go": other}))
        text = "package p\nfunc f(x int32, uint8 func(int32) int32) int32 { return uint8(x) }"
        self.unknown(_fact("f.go", text, expr))

    def test_uncertain_input_and_unsupported_selections(self):
        self.unknown(_java("(byte) x", "double x = 1.0;"))
        self.unknown(_java("(byte) (int) 2.5"))
        self.unknown(_java("(byte) missing()"))
        self.unknown(_java("(byte) x++", "int x = 1;"))
        self.unknown(_java("(int) x", "var x = (byte) 127; x++;"))
        self.unknown(_java("1 + 2"))
        self.unknown(_java("(byte)" * 19 + "1"))
        self.unknown(_fact("f.c", "char f(int x) { return (char)x; }", "(char)x"))
        self.unknown(_fact("f.cpp", "long f(int x) { return (long)x; }", "(long)x"))

    def test_evidence_is_detached_and_snapshot_local(self):
        file = "T.java"
        text = "class T { int f() { int 数 = 300; return (byte) 数; } }"
        query = _span(text, "(byte) 数")
        view = Inspector({file: text})
        before = view.at(file, *query, facts="state")["facts"]["state"]
        first = view.at(file, *query, facts="conversions")["facts"]["conversions"]
        self.known(first, [300], [44], "none")
        sites = {s["role"]: s["byteOffset"] for s in first["evidence"]}
        self.assertEqual(sites["operand"], dict(zip(("start", "end"), _span(text, "数"), strict=True)))
        self.assertNotIn("数", json.dumps(first, ensure_ascii=False))
        first["output"]["values"].clear()
        first["evidence"].clear()
        again = view.at(file, *query, facts="state,conversions")["facts"]
        self.known(again["conversions"], [300], [44], "none")
        self.assertEqual(before, again["state"])
        updated = view.updated({file: text.replace("300", "100")})
        self.known(updated.at(file, *query, facts="conversions")["facts"]["conversions"], [100], [100], "all")
