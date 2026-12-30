"""Inert source fixtures for construction limits, independent of report wording."""
import unittest

from tree_sitter import Parser

from jstring.inspection import _Unit
from jstring.languages import grammar


def unit(body):
    source = "def top(color):\n" + body + "    return color\n"
    node = Parser(grammar("python")).parse(source.encode()).root_node.named_child(0)
    return _Unit(node, "python")


class LimitSignals(unittest.TestCase):
    def test_construction_limits(self):
        cases = [
            ("    color = 1\n" * 260, "control block limit exceeded"),
            ("    try:\n" + "        color = 1\n" * 260 + "    finally:\n        pass\n",
             "control block limit exceeded"),
            ("    " + "a" * 257 + " = color\n", "identifier length limit exceeded"),
            ("    return " + "(" * 100 + "color" + ")" * 100 + "\n", "binding depth limit exceeded"),
            ("".join(f"    shade{i} = color\n" for i in range(129)), "instruction unit limit exceeded"),
            ("    return [" + "1," * 1025 + "]\n", "unsupported instruction: return_statement"),
            ("    if color:\n        color = 2\n" * 70 + "    return [" + "color," * 70 + "]\n",
             "definition link limit exceeded"),
        ]
        for body, reason in cases:
            with self.subTest(reason=reason):
                for _ in range(2):
                    u = unit(body)
                    for _ in range(2):
                        report = u.data_slice.describe(u.node)
                        self.assertIn(reason, report["reasons"])
                        self.assertFalse(report["complete"])
                        self.assertNotIn("exhausted", report)
                        self.assertTrue(u.data_slice.exhausted)
                        self.assertTrue(u.reaching.exhausted)

    def test_unsupported_and_supported(self):
        for body, complete in [("    assert color\n", False), ("", True)]:
            u = unit(body)
            for _ in range(2):
                self.assertEqual(u.data_slice.describe(u.node)["complete"], complete)
                self.assertFalse(u.data_slice.exhausted)

    def test_report_text_is_not_a_signal(self):
        u = unit("    assert color\n")
        u.ir.reasons[:] = ["control block limit exceeded"]
        self.assertFalse(u.data_slice.exhausted)
        u = unit("    color = 1\n" * 260)
        u.ir.reasons[:] = ["unknown"]
        self.assertTrue(u.data_slice.exhausted)
