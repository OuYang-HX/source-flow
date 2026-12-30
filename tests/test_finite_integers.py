"""Pure classroom assertions. Java source is parsed and never run."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Request

SMALL = {"members": "private", "loops": "basic"}
WIDE = dict(SMALL, integers="java32")
ALL = dict(WIDE, members="declared", loops="structured")


def query(body, fields=""):
    source = ("class Paper { " + fields + " void fold(boolean flag) { " + body + " } }").encode()
    start = source.rindex(b"assert ")
    return Inspector({"Paper.java": source}), ("Paper.java", start, source.index(b";", start) + 1,
                                              "finite_assertions")


def ask(view, args, options):
    result = view.decide(Request(*args, options)).to_dict()
    if not result["answer"]:
        raise AssertionError(result)
    return result["answer"]["facts"][args[-1]]


class FiniteIntegerTests(unittest.TestCase):
    def solved(self, body, failures=(), *, fields="", options=WIDE):
        fact = ask(*query(body, fields), options)
        self.assertEqual(fact["status"], "solved", fact)
        self.assertEqual(fact["enabled"]["failureRows"], list(failures))
        self.assertEqual(fact["disabled"]["failureRows"], [])
        self.assertTrue(any("32-bit" in s for s in fact["assumptions"]))
        return fact

    def refused(self, body, reason="unsupported", **options):
        fact = ask(*query(body, **options), ALL)
        self.assertEqual(fact["status"], reason, fact)
        self.assertFalse(fact["complete"])
        for mode in ("enabled", "disabled"):
            self.assertNotIn("failureRows", fact[mode])
            self.assertEqual(fact[mode]["rows"], {})
            self.assertEqual(fact[mode]["witnesses"], [])

    def test_arithmetic_sign_and_edges(self):
        for term in ("-7 / 3 == -2", "7 % -3 == 1", "-7 % -3 == -1",
                     "-2147483648 / -1 == -2147483648", "-2147483648 % -1 == 0",
                     "2_147_483_647 + 1 == 0x8000_0000", "0x80000000 * -1 == -2147483648",
                     "0xffffffff - 2147483647 == -2147483648", "~0 == -1",
                     "-(-2147483648) == 0x80000000", "037777777777 == 0xffffffff",
                     "(1 << -1) == -2147483648", "(-8 >> 33) == -4",
                     "(-1 >>> 1) == 2147483647", "(-1 >>> 64) == -1",
                     "(0b110 ^ 5 | 8) == 11", "(~0 & 17) == 17",
                     '("x" + (0x7fffffff + 1)).length() == 12'):
            with self.subTest(term=term):
                self.solved("assert " + term + ";")

    def test_operator_families(self):
        self.solved("""
           int n = 0x7fffffff; n++; n -= 1; n += 1;
           n /= -1; n >>>= 1; n >>= 29; n <<= 2;
           n *= 7; n %= 9; n |= 16; n ^= 4; n &= 0xf; --n;
           assert n == 5;
        """)
        self.solved("boolean b = true; b &= flag; b ^= true; b |= false; assert b;", (1,))
        self.solved("assert !flag | (flag & true) ^ false;")

    def test_private_fields_helpers_and_structured_visits(self):
        self.solved("assert twice(ink) == -2;",
                    fields="private static final int ink = 0xffff_ffff; "
                           "private static int twice(int x) { return x << 1; }")
        got = self.solved("""
           int n = this.top;
           do {
              assert flag || n >= 0;
              ++n;
           } while(n < 0 && n != -2147483647);
        """, (0,), fields="final int top = 2147483647;", options=ALL)
        self.assertEqual(got["enabled"]["verdict"], "always-pass")
        self.assertEqual(got["enabled"]["laterFailureWitness"]["visit"], 2)
        self.assertEqual(got["disabled"]["visitCounts"], [2, 2])
        self.solved("int n = 4; switch(n << 29) {case -2147483648: n=1; break;} assert n==1;")

    def test_visited_and_unvisited_divisors(self):
        body = "int n = flag ? 1 : 0; "
        for term in ("!flag || 2 / n == 2", "!(flag && 2 % n != 0)", "(flag ? 1 / n : 1) == 1"):
            self.solved(body + "assert " + term + ";")
        self.solved(body + "assert true : 1 / n;")
        for term in ("!flag | 2 / n == 2", "flag & 2 % n == 0", "(flag ? 1 : 1 / n) == 1"):
            self.refused(body + "assert " + term + ";")
        self.refused(body + "assert flag : 1 / n;")
        self.refused("int n = flag ? 0 : 1; int m = 7; m %= n; assert m == 0;")

    def test_no_silent_width_or_reference_conversion(self):
        for term in ("1L == 1", "2147483648 == 0", "-(2147483648) < 0",
                     "0x100000000 == 0", "((short)7) == 7", "false & 1", "~flag",
                     "flag << 1", "true || 1L == 1", "1.0 / 7 == 0", "other.low == 4"):
            self.refused("assert " + term + ";")
        self.refused("boolean b = true; b += flag; assert b;")
        self.refused("int n; n /= 2; assert n == 0;")
        self.refused("assert 0b" + "0" * 127 + " == 0;", "exhausted")

    def test_contract_and_default_are_independent(self):
        view, key = query("assert 7 / 2 == 3;")
        options = [None, WIDE, SMALL, ALL, None, WIDE]
        results = view.decide_many([Request(*key, item) for item in options])
        self.assertEqual([r.reason.value for r in results],
                         ["unsupported", "solved", "unsupported", "solved", "unsupported", "solved"])
        self.assertEqual(results[1].to_dict(), results[-1].to_dict())
        self.assertEqual(results[0].to_dict(), results[2].to_dict())
        self.assertEqual(results[0].to_dict(), results[4].to_dict())
        for bad in (True, [], None, "long", 32):
            self.assertEqual(view.decide(Request(*key, dict(WIDE, integers=bad))).reason.value, "invalid_input")
        for bad in ({"integers": "java32"}, dict(ALL, other=True)):
            self.assertEqual(view.decide(Request(*key, bad)).reason.value, "invalid_input")

    def test_programmer_error_is_not_an_abstention(self):
        view, key = query("assert 1 / 2 == 0;")
        with patch("jstring.finite_integers.binary", side_effect=ValueError("broken extension")):
            with self.assertRaisesRegex(ValueError, "broken extension"):
                view.decide(Request(*key, WIDE))
