from unittest import TestCase

from tests.test_literal_text import inspect


class LiteralCuts(TestCase):
    def test_utf16_and_utf8_boundaries(self):
        java = 'class P { void f(boolean b){ String x = b ? "🌲X" : "🌲Y"; String y = x.substring(N); draw(y);}}'
        js = 'function f(b){let x = b ? "🌲X" : "🌲Y"; let y = x.slice(N); draw(y);}'
        go = '''package p
func page(b bool){
    x := "🌲Y"
    if b { x = "🌲X" }
    y := x[N:]
    draw(y)
}
'''
        py = "def page(b):\n    x = '🌲X' if b else '🌲Y'\n    y = x[N:]\n    draw(y)\n"
        for file, src, start in (("P.java", java, 2), ("p.js", js, 2), ("p.go", go, 4), ("p.py", py, 1)):
            self.assertEqual(inspect(file, src.replace("N", str(start)), "X"), [1], file)
            self.assertEqual(inspect(file, src.replace("N", str(start)), "🌲"), [], file)
            if start > 1:
                self.assertEqual(inspect(file, src.replace("N", "1"), "X"), "unsupported", file)
            self.assertEqual(inspect(file, src.replace("N", "29"), "X"),
                             [] if file in ("p.js", "p.py") else "unsupported", file)

    def test_default_whitespace_is_language_specific(self):
        java = 'class P { void f(boolean b){ String y = " X ".trim(); draw(y);}}'
        js = 'function f(b){let y = " X ".trim(); draw(y);}'
        self.assertEqual(inspect("P.java", java, "\xa0"), [0, 1])
        self.assertEqual(inspect("p.js", js, "\xa0"), [])
        js = js.replace("\xa0", "\ufeff").replace("trim()", "trimStart().slice(0, 1)")
        self.assertEqual(inspect("p.js", js, "X"), [0, 1])
        self.assertEqual(inspect("p.js", js, "\ufeff"), [])

    def test_python_helper_slices_and_boundary_cases(self):
        src = ("def short(x):\n    return x[1:3].rstrip()\n"
               "def page(b):\n    s = 'abc' if b else 'a b'\n    y = short(s)\n    draw(y)\n")
        self.assertEqual(inspect("p.py", src, " "), [0])
        self.assertEqual(inspect("p.py", src.replace("1:3", "2:1"), "b"), [])
        self.assertEqual(inspect("p.py", src.replace("1:3", ":"), "a"), [0, 1])
        for expr in ("1:3:2", "1:3,", "1:b", "-1:", "1:3,0"):
            self.assertEqual(inspect("p.py", src.replace("1:3", expr), "a"), "unsupported", expr)
        self.assertEqual(inspect("p.py", src.replace("rstrip()", "strip('ac')"), "a"), "unsupported")

    def test_limits_and_non_text(self):
        js = 'function f(b){let x = "abc"; let y = x.slice(2,1); draw(y);}'
        self.assertEqual(inspect("p.js", js, "b"), [])
        for expr in ("x.slice(1.5)", "x.slice(2, 1, 0)", "b.slice(0,1)", "x.trim(1)", "x.trim?.()"):
            self.assertEqual(inspect("p.js", js.replace("x.slice(2,1)", expr)), "unsupported", expr)
