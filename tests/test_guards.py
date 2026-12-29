"""Finite-domain and conservative boundary checks for local conditions."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from jstring import Inspector


def query(ext, source):
    prefix, expression, suffix = source.split("@")
    file = "panel." + ext
    view = Inspector({file: prefix + expression + suffix})
    start = len(prefix.encode())
    args = file, start, start + len(expression.encode())
    result = view.at(*args, facts="guards")["facts"]["guards"]
    assert result == view.at(*args, facts="guards")["facts"]["guards"]
    return result


def python(expression):
    return query("py", f"def row(flag):\n    if @{expression}@: return 1\n    return 0\n")


def js(expression):
    return query("js", "function layout(flag){if (@" + expression + "@) return 2;return 1;}")


class GuardTests(unittest.TestCase):
    def known(self, answer, verdict, yes, no, excluded=0):
        self.assertTrue(answer["complete"], answer)
        self.assertEqual(answer["reasons"], [])
        self.assertEqual(answer["verdict"], verdict)
        self.assertEqual(answer["inputs"], yes + no + excluded)
        self.assertEqual(answer["counts"], dict(true=yes, false=no, excluded=excluded))
        self.assertIn("selected condition", [r["role"] for r in answer["evidence"]])
        self.assertGreater(answer["steps"], 0)

    def unknown(self, answer):
        self.assertFalse(answer["complete"], answer)
        self.assertTrue(answer["reasons"])
        self.assertNotIn("counts", answer)
        self.assertNotIn("value", answer)

    def test_correlated_writes_and_early_returns(self):
        source = """class P {
          static int height(boolean a, boolean b){
            int u = 4;
            int v = 7;
            if (a){u += 2; v -= 2;}
            if (!a && b) return 1;
            if (@u+v == 11@) return 2;
            return 3;
          }
        }"""
        answer = query("java", source)
        self.known(answer, "always-true", 3, 0, 1)
        self.assertEqual(answer["assumptions"], [])
        self.known(query("java", source.replace("u+v == 11", "u<v")), "mixed", 1, 2, 1)
        self.known(query("java", source.replace("!a && b", "a || !a")), "unreachable", 0, 0, 4)

    def test_domain_is_explicit_and_does_not_drop_error_paths(self):
        result = python("flag or not flag")
        self.known(result, "always-true", 2, 0)
        self.assertTrue(result["assumptions"])
        self.unknown(python("flag or other"))
        self.unknown(js("flag && unresolved()"))
        self.unknown(python("flag or 1 / flag"))
        self.known(python("flag and 1 / flag"), "mixed", 1, 1)

    def test_short_circuit_returns_the_operand_and_preserves_sort(self):
        self.known(js("(flag || 7) === 7"), "mixed", 1, 1)
        self.known(js("(flag && 8) === 0"), "always-false", 0, 2)
        self.known(js("(flag && 8) == 0"), "mixed", 1, 1)
        self.known(python("(flag and 9) + (not flag) >= 1"), "always-true", 2, 0)
        self.known(js("!0 && !!2"), "always-true", 2, 0)

    def test_binary_exactness_and_rounding(self):
        self.known(js("(-7 / 2) * 2 === -7"), "always-true", 2, 0)
        self.known(python("-5 // 2 == -3 and -5 % 2 == 1"), "always-true", 2, 0)
        self.known(python("3 / 8 == 0.375"), "always-true", 2, 0)
        self.unknown(js("1/10 + 2/10 === 3/10"))
        self.unknown(python("0.1 * 10 == 1"))
        self.unknown(js("1 / -0 < 0"))

    def test_chained_comparisons_stop_on_the_first_false_link(self):
        self.known(python("2 < flag < outside"), "always-false", 0, 2)
        self.known(python("-1 <= flag < 1 < 2"), "mixed", 1, 1)
        self.unknown(python("0 < flag < outside"))
        self.unknown(python("flag is True"))

    def test_var_hoisting_and_tdz_are_not_interchangeable(self):
        src = "function p(b){if(b){var x=5;}if(@x === 5@)return 1;return 2;}"
        self.known(query("js", src), "mixed", 1, 1)
        self.unknown(query("js", src.replace("var", "let")))
        self.known(query("js", "function p(){x=1;var x;if (@x === 1@) return 1;return 2;}"),
                   "always-true", 1, 0)
        self.unknown(query("js", "function p(){if (@x === 1@) return 1;let x=2;return x;}"))

    def test_native_conversions_are_conservative(self):
        self.known(query("c", "int f(){if (@1 && !0@) return 1;return 2;}"), "always-true", 1, 0)
        self.unknown(query("cpp", "int f(){if (@-1 < 1u@) return 1;return 2;}"))
        self.unknown(query("rs", "fn f()->u8 {let x=0;let y=x-1;if @y<1@ {return x;}return y;}"))
        self.unknown(query("java", "class X{int f(){byte x=127;x++;if(@x>0@)return 1;return 2;}}"))
        self.unknown(query("java", "class X{int f(){if(@(true ? 1 : 0.5)/2==0@)return 1;return 2;}}"))

    def test_multi_scope_flow(self):
        source = ("package ui\nfunc p(b bool) int {v:=3;if b {v:=1; _=v}; "
                  "if @v==3@ {return 1};return 2}")
        self.known(query("go", source), "always-true", 2, 0)
        self.unknown(query("py", "def p(b):\n    if b: v=1\n    if @v==1@:return 2\n"))

    def test_limits_and_partial_expressions(self):
        self.unknown(query("js", "function p(a,b,c,d,e,f,g,h,i){if (@a@) return 1;return 2;}"))
        self.unknown(query("py", "def p(b):\n    if @b@ or not b: return 1\n"))
        for name in ("_MAX_STEPS", "_MAX_BLOCKS", "_MAX_DEPTH", "_MAX_EVIDENCE"):
            with self.subTest(name=name), patch("jstring.guards." + name, 0):
                self.unknown(python("flag and not flag"))

    def test_finite_valuations_are_not_deduplicated_by_result(self):
        source = "function p(a,b,c,d,e,f,g,h){if (@a&&b&&c&&d&&e&&f&&g&&h@)return 1;return 2;}"
        self.known(query("js", source), "mixed", 1, 255)
