"""Synthetic label pairs exercise the shared finite-string domain directly."""
import unittest
from itertools import product

from jstring.model import MAX_LENGTH, MAX_VALUES, cache_arg, concat, join, literal, unknown
from jstring.proof import collecting
from jstring.snapshot import Memo


def columns(rows):
    first, *more = rows
    result = tuple(map(literal, first))
    for row in more:
        token = object()
        result = tuple(join(previous, literal(word), token)
                       for previous, word in zip(result, row, strict=True))
    return result


class ChoiceTests(unittest.TestCase):
    def test_duplicate_prefix_and_suffix_combinations(self):
        for rows in product([("A", "1"), ("A", "2"), ("B", "1"), ("B", "2")], repeat=3):
            with self.subTest(rows=rows):
                prefix, suffix = columns(rows)
                result = concat(prefix, suffix)
                self.assertEqual(set(result.values), {a + b for a, b in rows})

    def test_nested_and_independent_choices_with_explanation(self):
        def build():
            a, b, c = columns([("A", "1", "a"), ("B", "2", "b"), ("A", "2", "c")])
            color, = columns([("Red",), ("Blue",)])
            return concat(concat(color, concat(a, literal("-"))), concat(b, c))

        plain = build()
        self.assertEqual(set(plain.values), {"RedA-1a", "RedB-2b", "RedA-2c",
                                             "BlueA-1a", "BlueB-2b", "BlueA-2c"})
        with collecting({}):
            traced = build()
        self.assertEqual(plain.to_dict(), traced.to_dict(explain=False))
        self.assertEqual(traced.to_dict()["explanation"]["steps"][-1]["op"], "concat")
        self.assertNotIn("_paths", repr(plain))

    def test_unmarked_join_does_not_invent_or_remove_constraints(self):
        choice = object()
        a = join(literal("首页"), literal("列表"), choice)
        b = join(literal("1"), literal("2"), choice)
        text = join(a, literal("其他"))
        self.assertEqual(set(concat(text, b).values), {"首页1", "列表2", "其他1", "其他2"})
        both = join(literal("A"), literal("B"))
        self.assertEqual(concat(both, both).values, ("AA", "AB", "BA", "BB"))

    def test_equal_values_with_distinct_choices_must_not_share_cached_paths(self):
        a, b = columns([("A", "1"), ("B", "2")])
        other, = columns([("A",), ("B",)])
        self.assertEqual(a, other)
        self.assertEqual(hash(a), hash(other))
        self.assertNotEqual(cache_arg(a), cache_arg(other))
        memo = Memo()

        def wrap(v):
            return memo.resolve(("tag", v), lambda: concat(literal("#"), v),
                                cache_key=("tag", cache_arg(v)))

        self.assertEqual(concat(wrap(a), b).values, ("#A1", "#B2"))
        self.assertEqual(concat(wrap(other), b).values, ("#A1", "#A2", "#B1", "#B2"))

    def test_only_reachable_combinations_count_towards_limits(self):
        rows = [(str(i), str(i)) for i in range(MAX_VALUES)]
        a, b = columns(rows)
        self.assertEqual(concat(a, b).values, tuple(x + y for x, y in rows))
        self.assertEqual(concat(a, literal("x" * MAX_LENGTH)).kind, "unknown")
        self.assertEqual(concat(a, join(literal("1"), literal("2"))).kind, "unknown")
        long_text = "x" * MAX_LENGTH
        x, y = columns([(long_text, ""), ("", "y")])
        self.assertEqual(concat(x, y).values, (long_text, "y"))
        self.assertEqual(join(a, unknown("missing"), object()).reason, "missing")

    def test_widening_never_discards_late_strings(self):
        # Independent choices produce many more paths than distinct labels.
        left, = columns([(x,) for x in "ababc"])
        right, = columns([(x,) for x in "12122"])
        self.assertEqual(set(concat(left, right).values), {x + y for x in "abc" for y in "12"})
        rows = [("A", "1"), ("B", "2")] * 50 + [("Z", "1")]
        a, b = columns(rows)
        # A conservative fallback may also produce extra combinations.
        result = concat(a, b)
        self.assertLessEqual({x + y for x, y in rows}, set(result.values))
        self.assertLessEqual(set(result.values), {x + y for x in "ABZ" for y in "12"})
