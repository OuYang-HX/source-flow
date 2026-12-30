"""Source-only checks for bounded drawing counters."""
import unittest

from jstring.finite_assertions import describe
from jstring.inspection import Inspector
from jstring.structure import enclosing


def query(body, members="", args="boolean ink", selection=None):
    source = f"class Canvas {{ {members} void draw({args}) {{ {body} }} }}"
    file = "Canvas.java"
    inspector = Inspector({file: source})
    start = source.rindex("assert") if selection is None else source.rindex(selection)
    end = source.index(";", start) + 1 if selection is None else start + len(selection)
    node = inspector.evaluator.exact_node(file, start, end)
    unit = inspector._unit(enclosing(node), "java")
    return describe(inspector._ensure_flow(), file, node, unit)


class FiniteAssertions(unittest.TestCase):
    def test_switch_and_helper(self):
        result = query("""
            int dots = 0;
            if (ink) dots = 1;
            switch (dots) {
              case SMALL: dots++; break;
              default: dots = 3;
            }
            assert fits(dots);
        """, """
            private static final int SMALL = 0;
            private static boolean fits(int count) { return count <= 2; }
        """)
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["enabled"]["rows"]["passed"], [0])
        self.assertEqual(result["enabled"]["rows"]["stopped"], [1])
        self.assertEqual(result["disabled"]["rows"]["skipped"], [0, 1])
        self.assertEqual(result["enabled"]["witnesses"][1]["arguments"], [True])
        self.assertIsNone(result["disabled"]["witnesses"][0]["path"][-1]["value"])

    def test_first_visit(self):
        result = query("for (int i = 0; i < 3; i++) { assert i == 0; }", args="")
        self.assertEqual(result["enabled"]["verdict"], "always-pass", result)
        self.assertEqual(result["inputs"], 1)

    def test_earlier_stop_return_and_bypass(self):
        result = query("assert ink; if (dark) return; if (ink) assert dark;",
                       args="boolean ink, boolean dark")
        self.assertEqual(result["enabled"]["rows"]["earlierStop"], [0, 2])
        self.assertEqual(result["enabled"]["rows"]["stopped"], [1])
        self.assertEqual(result["disabled"]["rows"]["returned"], [2, 3])
        self.assertEqual(result["disabled"]["rows"]["bypassed"], [0])

    def test_fallthrough_and_string(self):
        result = query("""
            String line;
            line = "";
            int n = 0;
            switch (n) {
              case 0: line = "ab";
              case 1: n = line.length(); break;
            }
            assert n == 2;
        """)
        self.assertEqual(result["enabled"]["verdict"], "always-pass", result)

    def test_no_partial_results(self):
        for result, status in [
            (query("assert false; while (ink) {} assert ink;"), "exhausted"),
            (query("if (false) paint(); assert ink;"), "unsupported"),
            (query("assert ink;", selection="ink"), "unsupported"),
            (query("assert ink > 0;", args="int ink"), "unsupported"),
            (query("assert ink;", "private static final int ink = 1;"), "unsupported"),
            (query("assert stroke();", "private static boolean stroke(){ return stroke(); }"), "unsupported"),
        ]:
            self.assertEqual(result["status"], status, result)
            for mode in ("enabled", "disabled"):
                self.assertEqual(result[mode]["rows"], {})
                self.assertEqual(result[mode]["witnesses"], [])
