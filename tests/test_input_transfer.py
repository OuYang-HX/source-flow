"""Text-only classroom drawing examples for reverse input transfers."""
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.callers import Callers, CallerIndexExhausted, CallerIndexUnavailable
from jstring.input_transfer import describe
from jstring.structure import SyntaxIndexExhausted, enclosing


PAINT = "def paint(tone): return tone\n"
DIRECT = PAINT + "def top(color): return paint(color)"


def fixture(source=DIRECT, suffix="py", **limits):
    file = "art." + suffix
    files = source if isinstance(source, dict) else {file: source}
    view = Inspector(files)
    view._ensure_resolver()
    callers = Callers(view.evaluator, view._resolver, view._unit, **limits)

    def select(path, token, last=False):
        raw = files[path].encode()
        start = raw.rindex(token) if last else raw.index(token)
        return view.evaluator.exact_node(path, start, start + len(token))

    def run(receiver=None, entry=None):
        target = receiver or select(file, b"tone")
        unit = view._unit(enclosing(target), view.evaluator.language_of(file))
        path = "top.py" if "top.py" in files else file
        return describe(callers, file, target, unit, entry_file=path,
                        entry=entry or select(path, b"color"))

    return run, callers, select


class TransferTests(unittest.TestCase):
    def test_scalar_forms(self):
        native = "int paint(int tone){return tone;} int top(int color){int x=color;return paint(x);}"
        ecma = "function paint(tone){return tone;} function top(color){let x=color;return paint(x);}"
        java = ("class Art {static int paint(int tone){return tone;} "
                "static int top(int color){int x=color;return paint(x);}}")
        for suffix, source in [
            ("py", PAINT + "def top(color):\n x=color\n return paint(x)"),
            ("js", ecma), ("ts", ecma), ("tsx", ecma), ("ets", ecma),
            ("java", java), ("c", native), ("cpp", native),
            ("go", "package ui\nfunc paint(tone int) int {return tone}\n"
                   "func top(color int) int {x:=color;return paint(x)}"),
            ("rs", "fn paint(tone:i32)->i32{tone} fn top(color:i32)->i32{let x=color;paint(x)}"),
        ]:
            with self.subTest(suffix=suffix):
                row = fixture(source, suffix)[0]()
                self.assertEqual(row["comparison"], "all-copies", row)
                self.assertEqual([s["kind"] for s in row["routes"][0]["steps"]],
                                 ["parameter-argument", "copy"])

    def test_replacement_keeps_both_outer_calls_and_literal_location(self):
        files = {"art.py": PAINT, "top.py": "from art import paint\n"
                 "def tile(x): return paint(7)\n"
                 "def top(color):\n tile(color)\n return tile(9)"}
        row = fixture(files)[0]()
        self.assertEqual(row["comparison"], "no-copy", row)
        self.assertEqual([[c["line"] for c in r["calls"]] for r in row["routes"]], [[2, 4], [2, 5]])
        for route in row["routes"]:
            self.assertEqual(route["relation"], "literal")
            start = files["top.py"].index("7")
            self.assertEqual(route["origin"], dict(line=2, file="top.py",
                                                   byteOffset=dict(start=start, end=start+1)))

    def test_reaching_definitions_and_slot_permutation(self):
        src = PAINT + ("def tile(a,b): return paint(b)\n"
                       "def top(color,alt):\n x=color\n if alt: x=alt\n return tile(1,x)")
        row = fixture(src)[0]()
        self.assertEqual(row["comparison"], "mixed", row)
        self.assertCountEqual([r["relation"] for r in row["routes"]], ["entry", "other"])
        for route in row["routes"]:
            self.assertEqual([s["index"] for s in route["steps"] if "index" in s], [0, 1])

    def test_incomplete_routes(self):
        for source in [
            DIRECT + "\ndef stray(x): return paint(x)",
            DIRECT + "\ndef stray(x): return missing(x)",
            DIRECT + "\ndef stray(x): return paint(1)",
            PAINT + "def top(color):\n paint(color)\n return top(color)",
            PAINT + "def top(color): return color",
            PAINT + "def top(color): return paint(color+1)",
            PAINT + "def top(color): return paint(color.x)",
            PAINT + "def top(color):\n if color: x=1\n return paint(x)",
            PAINT + "def tile(x):\n tile(x)\n return paint(7)\ndef top(color): return tile(color)",
        ]:
            with self.subTest(source=source):
                row = fixture(source)[0]()
                self.assertEqual(row["comparison"], "unknown", row)
                self.assertFalse(row["routes"])
                self.assertTrue(row["reasons"])

    def test_selection_and_snapshot(self):
        run, _, select = fixture()
        self.assertFalse(run(entry=select("art.py", b"color", True))["complete"])
        self.assertFalse(run(receiver=select("art.py", b"tone", True))["complete"])
        self.assertFalse(run(entry=fixture()[2]("art.py", b"color"))["complete"])

    def test_bounded_repeated_prefixes(self):
        for name in ("max_work", "max_edges", "max_depth"):
            self.assertEqual(fixture(**{name: 0})[0]()["status"], "exhausted")
        source = PAINT
        previous = "paint"
        for i in range(5):
            source += f"def m{i}(x):\n {previous}(x)\n return {previous}(x)\n"
            previous = f"m{i}"
        row = fixture(source + "def top(color): return m4(color)")[0]()
        self.assertEqual(row["status"], "exhausted", row)
        self.assertEqual(row["routes"], [])

    def test_index_categories_and_retry(self):
        run, callers, _ = fixture(max_calls=0)
        self.assertEqual(run()["status"], "exhausted")
        with self.assertRaises(CallerIndexExhausted):
            callers.index("python")
        run, callers, _ = fixture()
        with patch.object(callers.ev, "root_of", return_value=None):
            self.assertEqual(run()["status"], "unsupported")
        with self.assertRaises(CallerIndexUnavailable) as caught:
            callers.index("python")
        self.assertNotIsInstance(caught.exception, CallerIndexExhausted)

    def test_unexpected_failure_is_not_memoized(self):
        run, callers, _ = fixture()
        with patch.object(callers, "_build", side_effect=ValueError("unexpected")):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                run()
        self.assertTrue(run()["complete"])

    def test_syntax_budget_cause(self):
        _, callers, _ = fixture()
        with patch("jstring.callers._walk", side_effect=SyntaxIndexExhausted("size")):
            with self.assertRaises(CallerIndexExhausted) as caught:
                callers.index("python")
        self.assertIsInstance(caught.exception.__cause__, SyntaxIndexExhausted)
