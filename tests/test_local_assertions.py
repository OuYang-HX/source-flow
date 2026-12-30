"""Pure source checks in ordinary multi-method drawing lessons."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.engine import _line_data
from jstring.inspection import select_facts
from jstring.review_context import _fact_summary
from tests.test_route_queries import observe, span


FACT = "local_assertions"


def decide(source, selected, file="Colors.java"):
    view = Inspector({file: source})
    return view.decide(Request(file, **span(source, selected), fact=FACT))


class LocalAssertions(unittest.TestCase):
    def java(self, body, check):
        source = ("package colors; class Paint { int opacity; "
                  "public void draw(boolean flag) throws Exception { " + body + " " + check +
                  " } boolean ready(){return false;} }")
        return decide(source, check)

    def test_two_modes_after_writes(self):
        d = self.java('String s; if (flag) s = "ab"; else s = ""; int n = s.length();',
                      'assert n == 2 : "needs two";')
        self.assertEqual(d.reason, Reason.SOLVED, d.diagnostics)
        f = d.answer["facts"][FACT]
        self.assertEqual(f["enabled"]["rows"]["passed"], [1])
        self.assertEqual(f["enabled"]["rows"]["stopped"], [0])
        self.assertEqual(f["disabled"]["rows"]["skipped"], [0, 1])
        for mode in ("enabled", "disabled"):
            for row in f[mode]["witnesses"]:
                self.assertTrue(all(s["value"] is None for s in row["path"] if s["kind"] == "write"))
        self.assertNotIn('"ab"', json.dumps(f))

    def test_nullable_and_concatenation(self):
        d = self.java('String x = null; if (flag) x = "橙" + "🎨";',
                      'assert x != null && x.length() == 3;')
        self.assertEqual(d.reason, Reason.SOLVED, d.diagnostics)
        self.assertEqual(d.answer["facts"][FACT]["enabled"]["rows"]["passed"], [1])
        self.assertEqual(self.java('String x = null;', 'assert x.isEmpty();').reason, Reason.UNSUPPORTED)

    def test_no_runtime_type_or_effect_guess(self):
        for body, check in [('String x = "y";', 'assert x == "y";'),
                            ('', 'assert opacity == 0;'), ('', 'assert ready();'),
                            ('short s = 2;', 'assert s == 2;'),
                            ('int x = 2147483647;', 'assert x + 1 > x;'),
                            ('', 'assert true || ready();'), ('', 'assert flag : ready();')]:
            d = self.java(body, check)
            self.assertEqual(d.reason, Reason.UNSUPPORTED, (body, check))
            self.assertFalse(d.answer["facts"][FACT]["enabled"]["rows"])

    def test_independent_python_function_and_header(self):
        source = 'def frame(a): pass\ndef palette(b: bool):\n    if b: return\n    assert b'
        d = decide(source, "assert b", "art.py")
        self.assertEqual(d.reason, Reason.SOLVED, d.diagnostics)
        self.assertEqual(d.answer["facts"][FACT]["enabled"]["rows"]["returned"], [1])
        for declaration in ("# coding: unicode_escape", "# coding: latin-1"):
            text = declaration + "\ndef draw(b):\n    assert b"
            d = decide(text, "assert b", "art.py")
            self.assertEqual(d.reason, Reason.UNSUPPORTED)

    def test_original_positions_in_both_parsers(self):
        original = "def mark(b):\n    # 色\r    b = not b\r\n    assert b\n"
        self.assertEqual(_line_data(original.encode(), "python"), original.replace("色\r", "色\n").encode())
        self.assertEqual(_line_data(original.encode(), "javascript"), original.encode())
        for incremental in (True, False):
            base = Inspector({"art.py": original.replace("not b", "b")},
                             incremental_syntax=incremental)
            fresh = Inspector({"art.py": original})
            updated = base.updated({"art.py": original})
            for fact in ("assertion_paths", FACT):
                q = Request("art.py", **span(original, "assert b"), fact=fact)
                self.assertEqual(updated.decide(q), fresh.decide(q))
                self.assertEqual(updated.decide(q).answer["facts"][fact]["enabled"]["rows"]["passed"], [0])
                self.assertEqual(base.decide(Request("art.py", **span(original.replace("not b", "b"), "assert b"),
                                                     fact=fact)).answer["facts"][fact]["enabled"]["rows"]["passed"], [1])
            node = updated.evaluator.node_at("art.py", 4, 5)
            self.assertEqual(node.start_byte, original.encode().index(b"assert"))
            self.assertEqual(updated.evaluator._data["art.py"], original.encode())

    def test_unexpected_failure_is_visible(self):
        with patch("jstring.local_assertions._prepare", side_effect=ValueError("not a semantic rejection")):
            with self.assertRaisesRegex(ValueError, "semantic rejection"):
                self.java("", "assert flag;")

    def test_conditional_review_and_private_outputs(self):
        self.assertNotIn(FACT, select_facts("all"))
        src = {"art.py": "def draw(red):\n    assert red\n"}
        public = observe(src, "art.py", "assert red", FACT)
        self.assertTrue(public["needsReview"])
        self.assertIn("after-local_assertions-conditional-domain", public["reasons"])
        for report in (public["after"], _fact_summary(public["after"])):
            for k in ("enabled", "disabled"):
                mode = report["facts"][FACT][k]
                self.assertNotIn("rows", mode)
                self.assertNotIn("witnesses", mode)
