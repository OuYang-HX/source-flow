"""Inventory and contract checks only. The decisions are hand labels."""

from collections import Counter
from itertools import product
from unittest import TestCase

from evaluation.quality.rewrite_cards import POLICIES, cards


_MODELS = {"equivalent", "delimiter", "roundtrip", "alternate", "mixed",
           "unicode", "incomplete", "repeated", "position"}


class RewriteCards(TestCase):
    def test_inventory(self):
        rows = cards()
        self.assertEqual(len(rows), 108)
        self.assertEqual({(r["model"], r["split"]) for r in rows},
                         set(product(_MODELS, ("calibration", "heldout"))))
        pairs = set()
        counts = Counter()
        for row in rows:
            self.assertEqual(set(row), {"model", "split", "night", "day", "actual", "expected"})
            titles = row["night"], row["day"]
            for title in titles:
                self.assertEqual(title.count("|"), 1)
                self.assertTrue(all(title.split("|")))
                self.assertNotIn('"', title)
                self.assertNotIn(chr(92), title)
            pairs.add(tuple(title.replace("|", "") for title in titles))
            actual, expected = row["actual"], row["expected"]
            if actual is None:
                self.assertIsNone(expected)
                label = "protection"
            else:
                for bits in (actual, expected):
                    self.assertIs(type(bits), list)
                    self.assertEqual(len(bits), 2)
                    self.assertTrue(all(type(bit) is bool for bit in bits))
                label = "different" if actual != expected else "same"
            counts[row["model"], row["split"], label] += 1
        self.assertEqual(len(pairs), 108)
        for model, split in product(_MODELS, ("calibration", "heldout")):
            self.assertEqual([counts[model, split, key] for key in ("different", "same", "protection")],
                             [3, 2, 1], (model, split))

    def test_policy_shapes(self):
        self.assertEqual(set(POLICIES), _MODELS)
        for model, policy in POLICIES.items():
            with self.subTest(model=model):
                self.assertEqual(set(policy), {"actual", "expected", "relation"})
                self.assertEqual(policy["relation"], "different")
                self.assertNotEqual(policy["actual"], policy["expected"])
                self.assertEqual(policy["actual"]["test"], policy["expected"]["test"])
                for side in ("actual", "expected"):
                    spec = policy[side]
                    self.assertEqual(set(spec), {"kind", "steps", "test"})
                    self.assertEqual(spec["kind"], "rewrite")
                    self.assertEqual(spec["test"]["kind"], "pattern")
                    self.assertTrue(spec["test"]["pattern"])
                    self.assertTrue(1 <= len(spec["steps"]) <= 4)
                    for step in spec["steps"]:
                        if step["op"] == "normalize":
                            self.assertEqual(set(step), {"op", "form"})
                            self.assertIn(step["form"], {"NFC", "NFD", "NFKC", "NFKD"})
                        else:
                            self.assertEqual(set(step), {"op", "old", "new", "scope"})
                            self.assertEqual(step["op"], "replace")
                            self.assertTrue(1 <= len(step["old"]) <= 16)
                            self.assertLessEqual(len(step["new"]), 16)
                            self.assertIn(step["scope"], {"all", "first", "last", "prefix", "suffix"})

    def test_fresh_labels(self):
        first = cards()
        second = cards()
        first[0]["actual"].clear()
        first[0]["expected"].clear()
        self.assertEqual(cards(), second)
