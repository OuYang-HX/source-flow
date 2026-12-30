import unittest

from jstring.decision_errors import Exhausted
from jstring.guard_values import UnmodeledCondition
from jstring.java_int_domain import binary, literal, unary

MIN, MAX = -(1 << 31), (1 << 31) - 1
DEC = "decimal_integer_literal"


class JavaIntDomainTests(unittest.TestCase):
    def test_literals(self):
        for kind, raw, value in [
            ("decimal", b"0", 0), ("decimal", b"2__147_483_647", MAX),
            ("hex", b"0Xffff_FFFF", -1), ("octal", b"0__20000000000", MIN),
            ("binary", b"0B1_0", 2), ("binary", b"0b" + b"0" * 126, 0),
        ]:
            self.assertEqual(literal(kind + "_integer_literal", raw), value)
        operand = literal(DEC, b"2147483648", negative_operand=True)
        self.assertEqual(unary("-", operand), MIN)
        with self.assertRaises(Exhausted):
            literal(DEC, b"1" * 129)

    def test_invalid_literals(self):
        for kind, cases in [
            ("decimal", [b"", b"00", b"-1", b"+0", b"1L", b"1_", b"_2",
                         b"2147483648", b"1\n", "0"]),
            ("binary", [b"0b_1", b"0b2", b"0b1" + b"0" * 32]),
            ("octal", [b"0", b"08", b"040000000000"]),
            ("hex", [b"0x", b"0x_F", b"0x100000000", b"0x1l"]),
            ("unknown", [b"0"]),
        ]:
            for raw in cases:
                self.assertRaises(UnmodeledCondition, literal, kind + "_integer_literal", raw)
        self.assertRaises(UnmodeledCondition, literal, DEC, b"2147483649", negative_operand=True)
        self.assertRaises(UnmodeledCondition, literal, DEC, b"1", negative_operand=1)

    def test_division(self):
        for a in (MIN, -7, -1, 0, 1, 7, MAX):
            for b in (MIN, -3, -1, 1, 3, MAX):
                q, r = binary("/", a, b), binary("%", a, b)
                self.assertEqual(binary("+", binary("*", q, b), r), a)
                self.assertLess(abs(r), abs(b))
                if r:
                    self.assertEqual(r < 0, a < 0)
        self.assertEqual(binary("/", MIN, -1), MIN)
        for op in ("/", "%"):
            self.assertRaises(UnmodeledCondition, binary, op, 1, 0)

    def test_wrap_and_shift(self):
        self.assertEqual(binary("+", MAX, 1), MIN)
        self.assertEqual(binary("-", MIN, 1), MAX)
        self.assertEqual(binary("*", MAX, 2), -2)
        self.assertEqual(binary("<<", 1, -1), MIN)
        self.assertEqual(binary(">>", MIN, 63), -1)
        self.assertEqual(binary(">>>", -1, 33), MAX)
        self.assertEqual(binary(">>>", MIN, 32), MIN)
        self.assertEqual(unary("~", unary("+", MAX)), MIN)

    def test_types(self):
        class Derived(int):
            pass

        for value in (MIN - 1, MAX + 1, 1.0, None, Derived(1)):
            self.assertRaises(UnmodeledCondition, unary, "+", value)
            self.assertRaises(UnmodeledCondition, binary, "==", value, value)
        for args in [("==", True, 1), ("+", True, False), ("&&", True, True),
                     ("<", False, True), ([], 0, 0), ("**", 1, 1)]:
            self.assertRaises(UnmodeledCondition, binary, *args)
        self.assertRaises(UnmodeledCondition, unary, "!", 1)
        self.assertRaises(UnmodeledCondition, unary, "-", True)
        self.assertIs(unary("!", True), False)
        for op in ("&", "|", "^", "==", "!="):
            self.assertIs(binary(op, True, False), op in ("|", "^", "!="))
        for op in ("<", "<=", ">", ">=", "==", "!="):
            self.assertIs(binary(op, MIN, MAX), op in ("<", "<=", "!="))
