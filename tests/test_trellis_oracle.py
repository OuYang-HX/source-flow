"""Input-only examples for the scalar caller cross-check."""
import unittest

from evaluation.quality.trellis_oracle import check


def locate(source, token):
    data = source.encode()
    start = data.index(token.encode())
    return [start, start + len(token.encode())]


class CallerOracle72(unittest.TestCase):
    def test_frontends(self):
        typed = "function ink(x: number): number { let y: number = x + 17; return y; }"
        programs = {
            "java": "class P { static int ink(int x) { int y = x + 17; return y; } }",
            "python": "# 画布\ndef ink(x):\n    y = x + 17\n    return y\n",
            "javascript": "function ink(x) { const y = x + 17; return y; }",
            "typescript": typed,
            "tsx": typed,
            "arkts": typed,
            "c": "int ink(int x) { int y = x + 17; return y; }",
            "cpp": "int ink(int x) { auto y = x + 17; return y; }",
            "go": "package art\nfunc ink(x int) int { y := x + 17; return y }\n",
            "rust": "fn ink(x: i32) -> i32 { let y = x + 17; y }",
        }
        for language, source in programs.items():
            with self.subTest(language=language):
                start = source.encode().rindex(b"y")
                self.assertEqual(check(language, source, start, start + 1, snapshot=True), {
                    "expected": "parameter-component",
                    "leaves": [locate(source, "x"), locate(source, "17")],
                })

    def test_correlated_actuals(self):
        source = """def blend(a, b):
    hue = a + b
    return hue
def left(x):
    return blend(11, x)
def right(z):
    return blend(z, 22)
"""
        start = source.rindex("hue")
        answer = check("python", source, start, start + 3, snapshot=True)
        self.assertEqual(answer, {
            "expected": "parameter-component",
            "leaves": [locate(source, t) for t in ("x", "11", "z", "22")],
        })
        source += "def fixed():\n    return left(33)\n"
        self.assertEqual(check("python", source, start, start + 3, snapshot=True), {
            "expected": "mixed",
            "leaves": [locate(source, t) for t in ("11", "z", "22", "33")],
        })

    def test_argument_stops_at_current_function(self):
        source = """def first(a, b):
    return a + a
def shade(x):
    y = 31
    y = (x + 41)
    draw(first(y, 51))
def root():
    shade(61)
"""
        self.assertEqual(check("python", source, *locate(source, "first(y, 51)"), snapshot=False), {
            "expected": "parameter-component",
            "leaves": [locate(source, t) for t in ("x", "41")],
        })
        self.assertIsNone(check("python", source, *locate(source, "y, 51"), snapshot=False))

    def test_abstains(self):
        for rhs in ("7 * x", "missing(x)", "loop(x)", "unknown", "x if x else 7"):
            source = f"def loop(x):\n    y = {rhs}\n    return y\n"
            start = source.rindex("y")
            with self.subTest(rhs=rhs):
                self.assertIsNone(check("python", source, start, start + 1, snapshot=True))

    def test_literal_and_size_limit(self):
        source = "def line():\n    draw((32 + 43))\n"
        bounds = locate(source, "(32 + 43)")
        self.assertEqual(check("python", source, *bounds, snapshot=False), {
            "expected": "literal-only",
            "leaves": [locate(source, t) for t in ("32", "43")],
        })
        self.assertIsNone(check("python", source + " " * 20000, *bounds, snapshot=False))
