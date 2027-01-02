"""Match a saved color mix with the arithmetic in a drawing helper."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "expression_reuse"
OPTIONS = dict(property="available", model="integers", helpers="snapshot")
SUM = "x + y"
CALL = "mix(y,x)"


def drawings():
    for ext, signature, local in (
        ("py", "def %s(%s, %s):", "held = "),
        ("java", "static int %s(int %s, int %s) {", "int held = "),
        ("go", "func %s(%s int, %s int) int {", "held := "),
        ("rs", "fn %s(%s: i32, %s: i32) -> i32 {", "let held = "),
        ("c", "int %s(int %s, int %s) {", "int held = "),
        ("cpp", "int %s(int %s, int %s) {", "int held = "),
        ("js", "function %s(%s, %s) {", "let held = "),
        *((ext, "function %s(%s: number, %s: number): number {", "let held: number = ")
          for ext in ("ts", "tsx", "ets")),
    ):
        path = "src/lib.rs" if ext == "rs" else "Palette." + ext
        prefix = {"go": "package art\n", "java": "class Palette {\n"}.get(ext, "")
        suffix = "}\n" if ext == "java" else ""
        semi = "" if ext in ("py", "go") else ";"
        end = "\n" if ext == "py" else "\n}\n"
        mix = signature % ("mix", "a", "b")
        paint = signature % ("paint", "x", "y")
        for op, saved, selected, expected in (
            ("+", CALL, SUM, "present"),
            ("-", CALL, SUM, "absent"),
            ("+", SUM, CALL, "present"),
        ):
            source = (prefix + mix + f"\n    return a {op} b" + semi + end
                      + paint + "\n    " + local + saved + semi
                      + f"\n    return held + ({selected})" + semi + end + suffix)
            yield path, source, selected, expected


class ReuseHelpersLanguages(TestCase):
    def test_saved_call_and_saved_arithmetic(self):
        for path, source, selected, expected in drawings():
            with self.subTest(path=path, selected=selected, expected=expected):
                start = source.encode().rindex(selected.encode())
                req = Request(path, start, start + len(selected), FACT, OPTIONS)
                fact = Inspector({path: source}).decide(req).answer["facts"][FACT]
                self.assertEqual(fact["comparison"], expected, fact.get("reasons"))
