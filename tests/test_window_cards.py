"""Independent examples for drawing windows and maximal witness replay."""

import unittest
from collections import Counter

from evaluation.quality.window_cards import cards, verify


class WindowCardsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(cards())
        cls.index = {(c["query"]["id"].split("/")[1], c["start"]): c for c in cls.rows}

    def test_split_and_positions(self):
        self.assertEqual(Counter(c["split"] for c in self.rows), {"calibration": 40, "held": 818})
        self.assertEqual(len({(c["query"]["id"], c["start"]) for c in self.rows}), 858)
        for card in self.rows:
            q = card["query"]
            self.assertEqual(card["split"], "calibration" if "/manual-" in q["id"] else "held")
            self.assertEqual(set(q["contract"]), {"initial", "lanes", "peer"})
            lane = q["contract"]["lanes"][0]
            self.assertLess(lane[card["start"]]["start"], q["target"]["start"])
            expected = [r for r in ("before", "inside", "after", "unobserved")
                        if r in card["regions"]]
            self.assertTrue(expected)
            self.assertEqual(card["regions"], expected)
            self.assertIs(type(card["marginal"]), bool)
            if "inside" in expected:
                self.assertTrue(card["marginal"])

    def test_two_starts(self):
        # Three ordinary west steps, two east steps, anchors (3, 1).
        first = self.index["enum-one-4", 0]
        second = self.index["enum-one-4", 1]
        self.assertEqual(first["regions"], ["before", "inside", "after"])
        self.assertEqual(verify(first, [1, 2, 1, 1, 2]), ("inside", [3, 2]))
        self.assertEqual(verify(second, [1, 2, 1, 1, 2]), ("before", [3, 2]))
        self.assertEqual(verify(second, [1, 1, 1, 2, 2]), ("after", [3, 2]))

    def test_marginal_false_positive(self):
        # Each lane takes and returns the same counter. Neither can take it
        # between the other's take and return, but either may go first.
        card = self.index["enum-one-164", 0]
        self.assertEqual(card["regions"], ["before", "after"])
        self.assertTrue(card["marginal"])
        self.assertEqual(verify(card, [2, 2, 1, 1, 1]), ("before", [3, 2]))
        self.assertEqual(verify(card, [1, 1, 2, 2, 1]), ("after", [3, 2]))

    def test_blocked_end(self):
        card = self.index["manual-11", 0]
        self.assertEqual(card["regions"], ["after", "unobserved"])
        self.assertFalse(card["marginal"])
        self.assertEqual(verify(card, [1, 2]), ("unobserved", [1, 1]))
        self.assertEqual(verify(card, [1, 1, 1, 2]), ("after", [3, 1]))
        for word in ([], [1], [2, 1], [1, 2, 1], [1, 2, 2], [True, 2],
                     [1.0, 2], [0, 2], [3, 2], (1, 2), None):
            with self.subTest(word=word), self.assertRaises(ValueError):
                verify(card, word)
