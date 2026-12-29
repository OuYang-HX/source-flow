"""Ordinary primitive facts, including exceptional and unsupported results."""
from unittest import TestCase
from unittest.mock import patch

from tests.test_truth import query


class TruthValueTests(TestCase):
    def check(self, ext, expression, direction=None, conditional=False):
        answer = query(ext, expression)
        if direction is None:
            self.assertFalse(answer["complete"], answer)
            self.assertTrue(answer["reasons"])
        else:
            self.assertTrue(answer["complete"], answer)
            self.assertEqual(answer["verdict"], "always-true" if direction else "always-false")
            self.assertEqual(answer["assumptions"], ["normal evaluation"] if conditional else [])

    def test_normal_result_requires_a_normal_path(self):
        for expr in ("x ? 2n/0n : 7n/0n", "(1n+2) || true", "(3n % 0n, 4)", "+1n"):
            self.check("js", expr)
        self.check("py", "2 if x else 0 % 0", True, True)
        self.check("js", "b ? 4n / 0n : 0", False, True)
        self.check("py", "1 if x else 0//0 if x else 2", True, True)
        self.check("py", "1 // (1-1) if x else 0/0")

    def test_identity_of_unknown_truth_tags(self):
        self.check("py", "(x and y) or not x or not y", True, True)
        self.check("py", "K and not K", False, True)
        self.check("js", "(b && !b) || (a && !a)", False, True)
        self.check("js", "a && !b")
        self.check("py", "x == x")
        self.check("js", "b === b")
        self.check("js", "x ? 1 : (x ? action() : 3)", True, True)

    def test_double_numbers_and_unordered_comparisons(self):
        for expr in ("(-1 / -0) > 0", "(-0 / 2) === +0", "1 / (2 / -0) === 0",
                     "1 / 0 === 3e400", "0/0 !== 0/0", "0.5 < 0.6", "1 % (1/0)"):
            self.check("js", expr, True)
        for expr in ("(0/0) <= 1", "(0/0) > 0", "0 / 0", "0.1 + 0.2 === 0.3",
                     "1 / 0 === -1 / 0", "0/0 || (1 % -0)", "0 / (1/0)"):
            self.check("js", expr, False)

    def test_bigint_bounds_and_mixed_operators(self):
        for expr in ("1n === 1", "-5n / 2n === -3n", "0x0n", "1n < -1"):
            self.check("js", expr, False)
        for expr in ("(-7n) % 3n == -1", "3n !== 3", "0b111n == 7", "0x10n * 2n === 32n"):
            self.check("ts", expr, True)
        self.check("js", "2n * 2")
        self.check("js", "0x" + "F" * 70 + "n")
        self.check("js", "1n + 'abc'")

    def test_distinct_ordering_and_comparison_domains(self):
        self.check("js", "'𐌀' < '￿'", True)
        self.check("py", "'𐌀' < '￿'", False)
        self.check("py", "b'a' > b'Z'", True)
        self.check("py", "b''", False)
        self.check("py", "b'字'")
        self.check("js", "null == void 0", True)
        self.check("js", "null === void 0", False)
        self.check("js", "false == ' 00 '", True)
        self.check("js", "'010' === 10", False)
        self.check("js", "typeof 0n === 'bigint'", True)

    def test_unsupported_operand_cannot_disappear_from_the_join(self):
        self.check("py", "act() if x else 7")
        self.check("js", "flag ? {} + 1 : true")
        self.check("py", "2 if x else 1 < None")
        self.check("js", "x && (x + 1)")
        with patch("jstring.truth._MAX_STATES", 1):
            self.check("py", "a or not a")
        self.check("js", "1 || a || b || c || d || e", True)
