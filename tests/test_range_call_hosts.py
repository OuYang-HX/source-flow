"""A complete drawing argument in a return or local initializer."""
from unittest import TestCase

from tests.test_guarded_range import FACT, LIMITS, ask
from tests.test_range_locations import drawings


CAPTURE = dict(LIMITS, selection="capture")
CALL = "emit(x+1)"


class RangeCallHosts(TestCase):
    def check(self, ext, source, expected, counts=None):
        fact = ask(source, "x+1", CAPTURE, "Palette." + ext).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], expected)
        if counts is not None:
            self.assertEqual((fact["reached"], fact["maximum"]), counts)

    def test_call_is_the_entire_return_value(self):
        for ext, source in drawings():
            with self.subTest(ext=ext):
                self.check(ext, source.replace("x + 1", CALL), "absent", (8, 7))

    def test_call_initializes_a_local_after_early_returns(self):
        declarations = {
            "py": "v =", "go": "v :=", "rs": "let v =",
            "java": "int v =", "c": "int v =", "cpp": "int v =",
        }
        for ext, source in drawings():
            with self.subTest(ext=ext):
                # Let one extra input through, so x=7 passes 8 to the brush.
                source = source.replace("x >= 7", "x >= 8")
                declaration = declarations.get(ext, "const v =")
                separator = "\n    " if ext in ("py", "go") else "; "
                body = declaration + " " + CALL + separator + "return v"
                self.check(ext, source.replace("return x + 1", body), "present", (9, 8))

    def test_rust_tail_expression(self):
        source = """fn shade(x: i32) -> i32 {
    if x < 0 { return 0; }
    emit(x+1)
}"""
        self.check("rs", source, "present", (31, 31))

    def test_arithmetic_and_nested_calls_are_not_direct_hosts(self):
        for ext, source in drawings():
            for value in ("2 + emit(x+1)", "choose(emit(x+1))"):
                with self.subTest(ext=ext, value=value):
                    self.check(ext, source.replace("x + 1", value), "unknown")

    def test_field_assignment_is_not_a_local_initializer(self):
        source = """class Palette {
    static int ink;
    static void shade(int x) {
        if (x < 0) { return; }
        Palette.ink = emit(x+1);
    }
}"""
        self.check("java", source, "unknown")
