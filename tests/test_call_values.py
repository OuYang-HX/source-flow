"""Pure arithmetic fixtures. No fixture is executed."""
import json
import unittest

from jstring.call_values import CallValues
from jstring.direct_calls import DirectCalls
from jstring.engine import Evaluator
from jstring.structure import enclosing


def analysis(files, **limits):
    ev = Evaluator(files)
    return CallValues(ev, DirectCalls(ev), **limits)


def selected(values, file, expression):
    root = values.evaluator.root_of(file)
    assert root and not root.has_error, root
    text = expression.encode()
    start = root.start_byte + root.text.rindex(text)
    node = values.evaluator.exact_node(file, start, start + len(text))
    assert node, (root, expression)
    return node


def fragment(files, item):
    span = item["byteOffset"]
    return files[item["file"]].encode()[span["start"]:span["end"]].decode()


class CallValueTests(unittest.TestCase):
    def known(self, fact, expected):
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(fact["reasons"], [])
        self.assertIs(type(fact["value"]), type(expected))
        self.assertEqual(fact["value"], expected)
        self.assertEqual(json.loads(json.dumps(fact, allow_nan=False)), fact)
        self.assertNotIn('"value":', json.dumps({k: v for k, v in fact.items() if k != "value"}))

    def unknown(self, fact):
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["reasons"])
        self.assertNotIn('"value":', json.dumps(fact))

    def test_local_declarations_and_arithmetic(self):
        scripts = {
            "panel.py": "def scale(n):\n    w = n * 2\n    return w\ndef panel():\n    return scale(2) + 1\n",
            "Panel.java": ("class Panel { static int scale(int n){ final int w = n*2; return w; }"
                           " static int panel(){ return scale(2) + 1; } }"),
            "panel.js": "function scale(n){ const w = n*2; return w; } const width = scale(2) + 1;",
            "panel.go": ("package ui\nfunc scale(n int) int { w := n * 2; return w }\n"
                         "func panel() int { return scale(2) + 1 }\n"),
            "panel.rs": "fn scale(n: i32) -> i32 { let w = n*2; w } fn panel() -> i32 { scale(2) + 1 }",
        }
        for ext in ("ts", "tsx", "ets"):
            scripts["panel." + ext] = ("function scale(n: number): number { const w: number = n*2; return w; }"
                                       " const width = scale(2) + 1;")
        for ext in ("c", "cpp"):
            scripts["panel." + ext] = ("int scale(int n){ const int w = n*2; return w; }"
                                       " int panel(void){ return scale(2) + 1; }")
        for file, text in scripts.items():
            with self.subTest(file=file):
                values = analysis({file: text})
                fact = values.describe(file, selected(values, file, "scale(2) + 1"))
                self.known(fact, 5)
                self.assertEqual(fact["kind"], "integer")
                self.assertEqual(len(fact["calls"]), 1)
                self.assertEqual(fragment(scripts, fact["calls"][0]["site"]), "scale(2)")

    def test_cross_file_helpers_and_immutable_evidence(self):
        files = {
            "panel.py": ("from metrics import pad\ndef panel():\n    size = 2\n    width = pad(size)\n"
                         "    return width + pad(3) + pad(2)\n"),
            "metrics.py": ("def scale(n):\n    width = n * 2\n    return width\n\n"
                           "def pad(n):\n    return scale(n) + 1\n"),
        }
        values = analysis(files)
        node = selected(values, "panel.py", "width + pad(3) + pad(2)")
        fact = values.describe("panel.py", node)
        self.known(fact, 17)
        self.assertEqual([item["line"] for item in fact["calls"]], [5, 1] * 3)
        self.assertEqual([fragment(files, item["site"]) for item in fact["calls"]],
                         ["pad(size)", "scale(n)", "pad(3)", "scale(n)", "pad(2)", "scale(n)"])
        self.assertEqual(fragment(files, fact["calls"][0]), "def pad(n):\n    return scale(n) + 1")
        self.assertEqual(len(values._memo), 4)
        fact["calls"][1]["byteOffset"]["start"] = -1
        again = values.describe("panel.py", node)
        self.known(again, 17)
        self.assertEqual(again["calls"][1]["byteOffset"]["start"], 0)

        changed = dict(files, **{"metrics.py": files["metrics.py"].replace("* 2", "* 3")})
        fresh = values.evaluator.updated(changed)
        with self.assertRaises(ValueError):
            CallValues(fresh, values.resolver)
        rebuilt = CallValues(fresh, DirectCalls(fresh))
        self.known(rebuilt.describe("panel.py", node), 24)
        self.known(values.describe("panel.py", node), 17)
        self.unknown(rebuilt.describe("metrics.py", selected(values, "metrics.py", "n * 2")))

    def test_java_static_and_ecma_named_import(self):
        cases = [
            ({"Panel.java": "class Panel { static int width(){ int n=3; return Layout.pad(n); } }",
              "Layout.java": "class Layout { static int pad(int n){ if (n < 4) return 4; return n; } }"},
             "Layout.pad(n)"),
            ({"panel.js": "import { pad } from './layout.js'; const width = pad(3);",
              "layout.js": "export const pad = n => n < 4 ? 4 : n;"},
             "pad(3)"),
        ]
        for files, expr in cases:
            source, target = files
            with self.subTest(source=source):
                values = analysis(files)
                fact = values.describe(source, selected(values, source, expr))
                self.known(fact, 4)
                self.assertEqual(fact["calls"][0]["file"], target)
                self.assertEqual(fact["calls"][0]["site"]["file"], source)

    def test_call_sites_and_argument_types(self):
        src = ("def echo(x):\n    return x\n\ndef panel():\n"
               "    first = echo(True)\n    second = echo(1)\n    return echo(echo(1.0))\n")
        values = analysis({"p.py": src})
        fact = values.describe("p.py", enclosing(selected(values, "p.py", "echo(1)")))
        self.known(fact, [True, 1, 1.0])
        self.assertEqual(fact["kind"], "call-sites")
        self.assertEqual([site["kind"] for site in fact["sites"]], ["boolean", "integer", "float"])
        self.assertEqual([site["line"] for site in fact["sites"]], [5, 6, 7])
        self.assertEqual(len(fact["calls"]), 4)
        self.assertEqual(len(values._memo), 3)

    def test_decided_branches_and_boolean(self):
        src = ("def pick(compact: bool, n: int):\n    if compact:\n        return n\n"
               "    elif n > 4:\n        return n + 1\n    else:\n        return n + 2\n"
               "def panel():\n    return pick(True, 5) + pick(False, 5) + pick(False, 1) == 14\n")
        values = analysis({"p.py": src})
        fact = values.describe("p.py", selected(values, "p.py", src.split("return ")[-1].strip()))
        self.known(fact, True)
        self.assertEqual(fact["kind"], "boolean")

    def test_no_partial_value_on_unknown_site(self):
        src = ("def pad(n):\n    return n + 1\n\n"
               "def panel(width):\n    gap = pad(1)\n    return gap + pad(width)\n")
        values = analysis({"p.py": src})
        unit = enclosing(selected(values, "p.py", "pad(width)"))
        fact = values.describe("p.py", unit)
        self.unknown(fact)
        self.assertEqual([site["kind"] for site in fact["sites"]], ["integer", "unknown"])
        self.known(values.describe("p.py", selected(values, "p.py", "pad(1)")), 2)

    def test_local_call_site_is_counted_once_under_budget(self):
        src = ("def inc(n): return n + 1\n"
               "def panel():\n    size = inc(2)\n    return inc(size)\n")
        values = analysis({"p.py": src}, max_calls=2)
        unit = enclosing(selected(values, "p.py", "inc(size)"))
        fact = values.describe("p.py", unit)
        self.known(fact, [3, 4])
        self.assertEqual([c["site"]["line"] for c in fact["calls"]], [3, 4])
        smaller = CallValues(values.evaluator, values.resolver, max_calls=1)
        self.unknown(smaller.describe("p.py", unit))

    def test_reject_unmodeled_calls(self):
        for file, source, expression in [
            ("p.py", "def pad(n=2): return n + 1\nwidth = pad()\n", "pad()"),
            ("p.py", "def pad(n): return n + 1\nwidth = pad(n=3)\n", "pad(n=3)"),
            ("p.py", "def pad(n):\n    n += 1\n    return n\nwidth = pad(2)\n", "pad(2)"),
            ("p.py", "def pad(n):\n    Ｋ = n\n    K = 3\n    return Ｋ\nwidth = pad(2)\n", "pad(2)"),
            ("p.py", "def pad(n):\n    redraw()\n    return n\nwidth = pad(2)\n", "pad(2)"),
            ("p.py", "def pad(n):\n    if n > 4: return n\nwidth = pad(2)\n", "pad(2)"),
            ("p.py", "def pad(n): return n / 3\nwidth = pad(2)\n", "pad(2)"),
            ("p.py", "def pad(n): return n\nwidth = pad('abc')\n", "pad('abc')"),
            ("p.py", "def pad(n): return n\ndef ui():\n    n=1\n    n=2\n    return pad(n)\n", "pad(n)"),
            ("p.js", "const pad = n => n; const width = ui.pad(2);", "ui.pad(2)"),
            ("P.java", "class P { int pad(int n){return n;} int width(){return pad(2);} }", "pad(2)"),
            ("P.java", "class P { static int pad(int n){byte x=1; return x+n;} "
                       "int width(){return pad(2);} }", "pad(2)"),
            ("P.java", "class P { static synchronized int pad(int n){return n;} "
                       "int width(){return pad(2);} }", "pad(2)"),
            ("p.ts", "function pad(n: string): string { return n; } const w = pad(2);", "pad(2)"),
            ("p.cpp", "int pad(volatile int n){return n;} int width(){return pad(2);}", "pad(2)"),
            ("p.cpp", "int pad(auto n){return n;} int width(){return pad(2);}", "pad(2)"),
            ("p.c", "int pad(int n){ unsigned char x=n; return x; } int width(){return pad(300);}", "pad(300)"),
            ("p.rs", "fn pad(n: u8) -> u8 { n } fn width() -> u8 { pad(2) }", "pad(2)"),
        ]:
            with self.subTest(source=source):
                values = analysis({file: source})
                self.unknown(values.describe(file, selected(values, file, expression)))

    def test_budget_and_recursion_do_not_depend_on_cache_hits(self):
        src = ("def inc(n): return n + 1\ndef pad(n): return inc(n)\n"
               "def margin(n): return pad(n)\ndef loop(n): return loop(n + 1)\n"
               "def panel(): return pad(1) + margin(1) + loop(1)\n")
        for limits in ({"max_depth": 2}, {"max_calls": 2}):
            cold = None
            for warm in (False, True):
                with self.subTest(limits=limits, warm=warm):
                    values = analysis({"p.py": src}, **limits)
                    if warm:
                        self.known(values.describe("p.py", selected(values, "p.py", "pad(1)")), 2)
                    fact = values.describe("p.py", selected(values, "p.py", "margin(1)"))
                    self.unknown(fact)
                    self.assertIn("limit exceeded", fact["reasons"][0])
                    if warm:
                        self.assertEqual(fact, cold)
                    else:
                        cold = fact
                    self.known(values.describe("p.py", selected(values, "p.py", "pad(1)")), 2)
                    bad = values.describe("p.py", selected(values, "p.py", "loop(1)"))
                    self.unknown(bad)
                    self.assertIn("recursive call", bad["reasons"])

    def test_cached_summary_still_charges_work(self):
        declarations = "".join(f"    size{i} = n\n" for i in range(60))
        src = f"def pad(n):\n{declarations}    return n\ndef panel():\n" + "    pad(2)\n" * 40
        values = analysis({"p.py": src})
        unit = enclosing(selected(values, "p.py", "pad(2)"))
        first = values.describe("p.py", unit)
        self.unknown(first)
        self.assertIn("call evaluation work limit exceeded", first["reasons"])
        self.assertEqual(values.describe("p.py", unit), first)


if __name__ == "__main__":
    unittest.main()
