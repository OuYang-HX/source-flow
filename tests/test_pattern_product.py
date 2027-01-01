"""Shortest distinguishing words for two whole-caption languages."""
from itertools import product
from unittest import TestCase

from jstring.pattern_product import compare


class PatternProduct(TestCase):
    def test_zero_length_is_a_witness(self):
        self.assertEqual(compare("", "ink"), (0, 3))
        self.assertEqual(compare("a*", "a+"), (0, None))
        self.assertEqual(compare("a{0}", "^$"), (None, None))

    def test_absolute_boundaries(self):
        self.assertEqual(compare("^rim$", "rim"), (None, None))
        self.assertEqual(compare("a^b", "a$b"), (None, None))
        self.assertEqual(compare("a$b", "^$"), (None, 0))
        self.assertEqual(compare("^a$", "a\n"), (1, 2))

    def test_boundaries_inside_repeated_groups(self):
        # Returning to the first assertion after reading a letter must fail.
        self.assertEqual(compare("(^a){1,3}", "a{1,3}"), (None, 2))
        self.assertEqual(compare("(a$)+", "a"), (None, None))

    def test_newline_is_the_only_dot_exception(self):
        for dialect in ("counted", "pattern"):
            self.assertEqual(compare(".", "[^\n]", dialect=dialect), (None, None))
            self.assertEqual(compare(".a", "[^b]a", dialect=dialect), (2, 2))
            self.assertEqual(compare("(.|\n)", ".", dialect=dialect), (1, None))

    def test_unicode_scalars_not_bytes_or_code_units(self):
        self.assertEqual(compare("🎨色", "色🎨色"), (2, 3))
        self.assertEqual(compare("[🎨-🎪]", "(🎨|🎩|🎪)"), (None, None))
        self.assertEqual(compare("[^🎨]", "[^🎨色]"), (1, None))

    def test_complement_at_scalar_boundaries(self):
        # The gap between these ranges consists entirely of surrogates.
        scalars = "[\x00-\ud7ff\ue000-\U0010ffff]"
        self.assertEqual(compare(scalars, "(.|\n)"), (None, None))
        self.assertEqual(compare("[^\x00-\U0010fffe]", "\U0010ffff"), (None, None))

    def test_shortest_witness_per_direction(self):
        # Both accept blue. The extra word is a, the missing word is red.
        a = "(palette|blue|a)"
        b = "(blue|crimson|red)"
        self.assertEqual(compare(a, b), (1, 3))
        self.assertEqual(compare(b, a), (3, 1))

    def test_counted_bounds_and_unbounded_tail(self):
        self.assertEqual(compare("(ab){2,4}", "(ab){3,}"), (4, 10))
        self.assertEqual(compare("x{0,}", "x*"), (None, None))
        self.assertEqual(compare("x{0,63}", "x*"), (None, 64))

    def test_nullable_repetition_terminates(self):
        for dialect in ("counted", "pattern"):
            self.assertEqual(compare("(a?)*", "a*", dialect=dialect), (None, None))
            self.assertEqual(compare("(ab)*", "(ab)+", dialect=dialect), (0, None))

    def test_different_structures_same_language(self):
        self.assertEqual(compare("^(ab|ac){2}$", "a[bc]a[bc]"), (None, None))
        self.assertEqual(compare("(a|b)*", "a*(ba*)*", dialect="pattern"), (None, None))

    def test_finite_palettes_by_explicit_word_sets(self):
        words = {"".join(chars) for chars in product("ab", repeat=3)}
        palettes = [
            ("[ab]{3}", words),
            ("a[ab]{2}", {w for w in words if w.startswith("a")}),
            ("[ab]{2}b", {w for w in words if w.endswith("b")}),
            ("(ab|baa|bbb)", {"ab", "baa", "bbb"}),
            ("b?", {"", "b"}),
        ]
        for (a, left), (b, right) in product(palettes, repeat=2):
            with self.subTest(actual=a, expected=b):
                self.assertEqual(compare(a, b), (min(map(len, left - right), default=None),
                                                 min(map(len, right - left), default=None)))
