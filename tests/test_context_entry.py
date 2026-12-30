"""Evaluation order before an explicitly selected call and public copies."""
import unittest

from tests.test_contexts import by_text, inspect


def source(expression):
    return ("class Grid {static int paint(int n){return §n§;} static int blank(){return 0;}"
            "static int draw(){return "+expression+";}}")


class ContextEntry(unittest.TestCase):
    def test_earlier_failed_arithmetic_keeps_entry_unresolved(self):
        for expr in ("9/blank()+paint(3)", "13%(blank()+0)+paint(3)", "(1/0)*paint(3)", "2%0+paint(3)"):
            row = inspect(source(expr),"java")
            self.assertFalse(row["complete"],row)
            self.assertIn("earlier arithmetic may prevent entry",row["reasons"])
            for case in row["contexts"]:
                self.assertIsNone(case["mayReach"])
                self.assertNotIn("value",case)

    def test_later_arithmetic_does_not_preclude_earlier_operand(self):
        for expr in ("paint(3)+9/blank()", "paint(3)*2+1%0", "7/2+paint(3)"):
            row = inspect(source(expr),"java")
            self.assertTrue(row["complete"],row)
            self.assertEqual([c["value"] for c in row["contexts"]],[3])

    def test_changed_sibling_and_deep_public_mutation(self):
        text = source("7/blank()+paint(3)")
        v,key = by_text(text,"java")
        new = v.updated({key[0]:text.replace("§","").replace("return 0;","return 2;")})
        for fact in ("contexts","allocation_contexts"):
            def ask(view):
                return view.at(*key,facts=fact)["facts"][fact]
            bad = ask(v)
            self.assertFalse(bad["complete"])
            self.assertTrue(ask(new)["complete"])
            for view in (v,new):
                a,b = ask(view),ask(view)
                a["contexts"][0]["calls"][0]["byteOffset"].clear()
                a["contexts"][0]["reasons"].append("altered")
                a["contexts"][0]["calls"].clear()
                a["contexts"][0]["value"] = 88
                a["evidence"][0]["byteOffset"].clear()
                a["byteOffset"].clear()
                a["reasons"].append("altered")
                a["limitations"].clear()
                self.assertEqual(ask(view),b)
