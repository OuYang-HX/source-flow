"""Exact boundary checks for binary32 and binary64 rounding."""

from fractions import Fraction
from unittest import TestCase

from jstring.binary_value import rounded
from jstring.decision_errors import Unsupported


# Width, fractional bits, minimum normal exponent, maximum normal exponent.
FORMATS = ((32, 23, -126, 127), (64, 52, -1022, 1023))


class BinaryValue(TestCase):
    def check_both_signs(self, bits, value, expected):
        for sign in (1, -1):
            with self.subTest(bits=bits, value=value, sign=sign):
                result = rounded(sign * value, bits)
                self.assertIsInstance(result, Fraction)
                self.assertEqual(result, sign * expected)

    def test_midpoints_choose_even_neighbor(self):
        for bits, fraction, _, _ in FORMATS:
            one = Fraction(1)
            step = Fraction(1, 2**fraction)
            self.check_both_signs(bits, one + step / 2, one)
            self.check_both_signs(bits, one + 3 * step / 2, one + 2 * step)
            # Just below one the spacing is half as large.
            self.check_both_signs(bits, one - step / 4, one)
            self.check_both_signs(bits, one - step / 3, one - step / 2)

    def test_tiny_offsets_on_either_side_of_a_tie(self):
        for bits, fraction, _, _ in FORMATS:
            step = Fraction(1, 2**fraction)
            midpoint = 1 + step / 2
            offset = step / 2**80
            self.check_both_signs(bits, midpoint - offset, Fraction(1))
            self.check_both_signs(bits, midpoint + offset, 1 + step)

    def test_minimum_subnormal_and_numeric_zero(self):
        for bits, fraction, emin, _ in FORMATS:
            step = Fraction(1, 2**(fraction - emin))
            self.check_both_signs(bits, Fraction(0), Fraction(0))
            self.check_both_signs(bits, step / 2, Fraction(0))
            self.check_both_signs(bits, 3 * step / 4, step)
            self.check_both_signs(bits, 3 * step / 2, 2 * step)
            self.assertEqual(rounded(-step / 3, bits), rounded(step / 3, bits))

    def test_subnormal_to_normal_boundary(self):
        for bits, fraction, emin, _ in FORMATS:
            normal = Fraction(1, 2**(-emin))
            step = normal / 2**fraction
            self.check_both_signs(bits, normal - step, normal - step)
            self.check_both_signs(bits, normal - 3 * step / 4, normal - step)
            self.check_both_signs(bits, normal - step / 2, normal)
            self.check_both_signs(bits, normal, normal)
            self.check_both_signs(bits, normal + step / 2, normal)

    def test_maximum_finite_and_overflow_midpoint(self):
        for bits, fraction, _, emax in FORMATS:
            step = Fraction(2**(emax - fraction))
            maximum = Fraction(2**(emax + 1)) - step
            midpoint = maximum + step / 2
            self.check_both_signs(bits, maximum - step / 2, maximum - step)
            self.check_both_signs(bits, maximum, maximum)
            self.check_both_signs(bits, midpoint - 1, maximum)
            for value in (midpoint, midpoint + 1, maximum + step):
                for sign in (1, -1):
                    with self.subTest(bits=bits, value=value, sign=sign):
                        with self.assertRaises(Unsupported):
                            rounded(sign * value, bits)

    def test_cancellation_after_rounding_operands(self):
        for bits, fraction, _, _ in FORMATS:
            step = Fraction(1, 2**fraction)
            left = rounded(1 + step / 2, bits)
            right = rounded(1 - step / 4, bits)
            self.assertEqual(rounded(left - right, bits), Fraction(0))
            self.assertEqual(rounded((1 + step / 2) - (1 - step / 4), bits), 3 * step / 4)
