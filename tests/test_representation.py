"""Exact numbers in small classroom declarations, parsed only as source text."""
from decimal import Decimal
import struct
import unittest

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.representation import describe
from jstring.scalar import scalar
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(view, file, start, end, **limits):
    ev = view.evaluator
    node = ev.exact_node(file, start, end)
    assert node and not ev.source_error(file), (file, start, end, ev.source_error(file))
    unit = view._unit(enclosing(node), ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit, **limits), view._unit)
    return flow, file, node, unit


def _fact(ext, marked, others=None, **limits):
    left, token, right = marked.split("@")
    file = "grid." + ext
    view = Inspector({file: left + token + right, **(others or {})})
    start = len(left.encode())
    return describe(*_select(view, file, start, start + len(token.encode()), **limits))


def _java(token):
    return _fact("java", f"class Grid {{ double width = @{token}@; }}")


def _js(token):
    return _fact("js", f"const width = @{token}@;")


def _rust(token):
    return _fact("rs", f"fn grid(){{let width = @{token}@;}}")


class RepresentationTests(unittest.TestCase):
    def unknown(self, row):
        self.assertFalse(row["complete"], row)
        self.assertTrue(row["reasons"])
        self.assertEqual(row["kind"], "unknown")
        self.assertFalse({"value", "radix", "exact", "format", "reasonCode"} & row.keys())
        self.assertEqual(row["evidence"], [])

    def integer(self, row, base, value):
        self.assertTrue(row["complete"], row)
        self.assertEqual((row["kind"], row["radix"], row["value"]), ("integer", base, value))
        self.assertIs(type(row["value"]), int)
        self.assertNotIn("format", row)

    def real(self, row, bits, reason="exact"):
        self.assertTrue(row["complete"], row)
        self.assertFalse(row["reasons"])
        self.assertEqual(row["kind"], "decimal")
        self.assertEqual(row["format"], f"binary{bits}")
        self.assertIs(row["exact"], reason == "exact")
        self.assertEqual(row["reasonCode"], reason)
        self.assertNotIn("value", row)

    def test_ieee_bit_patterns_to_full_decimal_expansions(self):
        for spec, patterns in (
            (">f", ("00000001", "007fffff", "00800000", "3f800001", "3dcccccd", "7f7fffff")),
            (">d", ("0000000000000001", "000fffffffffffff", "0010000000000000",
                    "3ff0000000000001", "3fb999999999999a", "7fefffffffffffff")),
        ):
            for pattern in patterns:
                with self.subTest(pattern=pattern):
                    number, = struct.unpack(spec, bytes.fromhex(pattern))
                    text = format(Decimal.from_float(number), "f")
                    if "." not in text:
                        text += ".0"
                    if spec == ">f":
                        self.real(_java(text + "f"), 32)
                    else:
                        self.real(_js(text), 64)

    def test_small_decimal_grid_against_round_trip(self):
        for integral in (0, 1, 17, 16777216, 16777217):
            for fraction in (0, 1, 10, 25, 50, 75, 99):
                text = f"{integral}.{fraction:02}"
                for spec, row in ((">d", _js(text)), (">f", _java(text + "F"))):
                    converted, = struct.unpack(spec, struct.pack(spec, float(text)))
                    self.assertTrue(row["complete"], row)
                    self.assertEqual(row["exact"], Decimal.from_float(converted) == Decimal(text))

    def test_extremes_are_membership_not_runtime_results(self):
        for token, reason in (("1e400", "overflow"), ("1e-400", "belowQuantum"), ("0e1200", "exact"),
                              ("9007199254740993.0", "precision"), ("0.10", "nonDyadic")):
            self.real(_js(token), 64, reason)
        self.real(_java("0.1f"), 32, "nonDyadic")
        self.real(_java("16777217.0f"), 32, "precision")
        self.real(_java("16777217.0"), 64)
        self.real(_java("2.50e-1F"), 32)
        self.real(_java(".5d"), 64)
        self.real(_java("5F"), 32)

    def test_java_signed_radix_and_suffixes(self):
        for token, radix, value in (("0x7fff_ffff", 16, 2147483647), ("0x80000000", 16, -2147483648),
                                    ("0xffffffff", 16, -1), ("0xffffffffL", 16, 4294967295),
                                    ("0xffff_ffff_ffff_ffffL", 16, -1), ("0x2d", 16, 45),
                                    ("0x1f", 16, 31), ("0b1010", 2, 10), ("012", 8, 10)):
            self.integer(_java(token), radix, value)
        self.unknown(_java("2147483648"))
        self.unknown(_java("0x100000000"))
        self.unknown(_java("0o27"))

    def test_leading_zero_and_prefix_dialects(self):
        for ext, layout in (("c", "int f(void){return @010@;}"), ("cpp", "int f(){return @010@;}"),
                            ("go", "package grid\nconst gap = @010@\n")):
            self.integer(_fact(ext, layout), 8, 8)
        self.integer(_rust("010"), 10, 10)
        self.integer(_fact("sql", "SELECT @010@;"), 10, 10)
        self.integer(_fact("py", "gap = @0o12@\n"), 8, 10)
        self.integer(_fact("py", "gap = @0x_FF@\n"), 16, 255)
        self.integer(_fact("go", "package grid\nconst gap = @0B1010@\n"), 2, 10)
        self.integer(_fact("cpp", "int f(){return @0b1010@;}"), 2, 10)
        self.integer(_fact("c", "int f(void){return @42U@;}"), 10, 42)
        self.unknown(_js("010"))
        self.unknown(_fact("py", "gap = @010@\n"))
        self.unknown(_fact("sql", "SELECT @0b11@;"))
        self.unknown(_fact("c", "int f(void){return @0129@;}"))

    def test_rust_context_and_suffix_ambiguity(self):
        self.integer(_rust("0xFF32u16"), 16, 65330)
        self.integer(_rust("0b1010_u8"), 2, 10)
        self.integer(_rust("127"), 10, 127)
        self.real(_rust("0.5_f64"), 64)
        self.real(_rust("16777217f32"), 32, "precision")
        for token in ("0.5", "128", "256u8", "128i8", "42usize"):
            self.unknown(_rust(token))
        self.unknown(_fact("rs", "fn grid(){layout!(@2@);}"))

    def test_package_level_go_format_and_shadowing(self):
        source = "package grid\nvar gap float32 = @16777217.0@\n"
        row = _fact("go", source)
        self.real(row, 32, "precision")
        self.assertEqual([s["role"] for s in row["evidence"]], ["literal", "declared"])
        self.real(_fact("go", source.replace("float32", "float64")), 64)
        self.unknown(_fact("go", source, {"other.go": "package grid\ntype float32 float64\n"}))
        self.unknown(_fact("go", source, max_nodes=0))
        self.unknown(_fact("go", source.replace("var gap", 'import "shapes"\nvar gap')))
        self.unknown(_fact("go", "package grid\nconst gap = @0.25@\n"))
        self.unknown(_fact("go", "package grid\nfunc f(){var gap float32 = @0.25@; _=gap}"))

    def test_number_expression_positions_and_platform_uncertainty(self):
        for ext in ("ts", "tsx", "ets"):
            self.real(_fact(ext, "let gap: number = @0.1@;"), 64, "nonDyadic")
        self.real(_fact("sql", "SELECT @0.125@;"), 64)
        for ext, source in (
            ("ets", "let gap = @0.5@;"), ("tsx", "type Gap = @3@;"), ("ts", "const gap: @3@ = 3;"),
            ("js", "const sizes={@2@: 4};"), ("js", "const gap = @42n@;"),
            ("py", "def f(x: @2@): pass\n"), ("py", "gap = @0.25@\n"),
            ("c", "double grid(void){return @0.25@;}"), ("cpp", "float grid(){return @0.25f@;}"),
            ("cpp", "auto gap = @42@_pixel;"), ("sql", "SELECT @'42'@;"),
        ):
            with self.subTest(ext=ext, source=source):
                self.unknown(_fact(ext, source))

    def test_resource_and_selection_limits(self):
        self.integer(_js("9007199254740991"), 10, 9007199254740991)
        for token in ("9007199254740992", "1e1201", "1e-1201", "1e999999", "1." + "0" * 1200,
                      "9" * 129, "1 + 2", "-3", "(0.1)"):
            self.unknown(_js(token))

    def test_snapshot_and_scalar_independence(self):
        source = "const 间距 = 0.1;"
        view = Inspector({"grid.js": source})
        start = source.encode().index(b"0.1")
        args = _select(view, "grid.js", start, start + 3)
        before = scalar(args[2], "javascript")
        row = describe(*args)
        self.real(row, 64, "nonDyadic")
        self.assertEqual(row["evidence"][0], dict(file="grid.js", line=1, role="literal",
                                                 byteOffset=dict(start=start, end=start + 3)))
        edited = view.updated({"grid.js": source.replace("0.1", "0.5")})
        revised = _select(edited, "grid.js", start, start + 3)
        self.real(describe(*revised), 64)
        self.unknown(describe(revised[0], *args[1:]))
        self.assertEqual(before, scalar(args[2], "javascript"))
        self.assertEqual(row, describe(*args))


if __name__ == "__main__":
    unittest.main()
