"""Structural checks on the frozen, hand-labelled virtual album inventory."""

from collections import Counter
from itertools import product
import unittest

from evaluation.quality.album_name_cards import MODELS, POLICIES, cases


class AlbumNameCardsTest(unittest.TestCase):
    def test_policies(self):
        self.assertEqual(MODELS, dict(boundary=22, relative=23, parent=24, rootedParent=25,
                                      cancellation=26, repeated=27, absolute=36, slash=37))
        self.assertEqual(set(POLICIES), set(MODELS))
        for policy in POLICIES.values():
            self.assertEqual(policy["relation"], "excess")
            self.assertNotEqual(policy["actual"], policy["expected"])
            for side in ("actual", "expected"):
                rule = policy[side]
                self.assertEqual((rule["kind"], rule["style"]), ("hierarchy", "slash"))
                self.assertTrue(rule["anchors"])
                self.assertLessEqual(set(rule["anchors"]), {"relative", "root"})
                self.assertIn(rule["maxAscents"], range(33))
                self.assertIn(rule["form"], ("any", "clean"))

    def test_captions(self):
        rows = cases()
        self.assertEqual(len(rows), 96)
        seen = set()
        for row in rows:
            pair = []
            for key in ("night", "day"):
                caption = row[key]
                self.assertRegex(caption, r"\A[一-鿿./]+\|[一-鿿./]+\Z")
                pair.append(caption.replace("|", ""))
            self.assertNotIn(tuple(pair), seen)
            seen.add(tuple(pair))

    def test_hand_labels(self):
        rows = cases()
        for model, split in product(MODELS, ("calibration", "heldout")):
            with self.subTest(model=model, split=split):
                counts = Counter()
                for row in rows:
                    if (row["model"], row["split"]) != (model, split):
                        continue
                    actual, expected = row["actual"], row["expected"]
                    if actual is None:
                        self.assertIsNone(expected)
                        counts["guard"] += 1
                        continue
                    for labels in (actual, expected):
                        self.assertIs(type(labels), list)
                        self.assertEqual(len(labels), 2)
                        self.assertTrue(all(type(bit) is bool for bit in labels))
                    excess = any(a and not e for a, e in zip(actual, expected, strict=True))
                    counts["present" if excess else "absent"] += 1
                self.assertEqual(counts, {"present": 3, "absent": 2, "guard": 1})
