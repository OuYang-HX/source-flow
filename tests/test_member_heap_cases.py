"""Mechanical checks on the hand-labelled classroom reference pairs."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.member_heap_cases import cases


_MAY = {
    ("member", "calibration"): [1], ("member", "heldout"): [0],
    ("outer", "calibration"): [0], ("outer", "heldout"): [1],
    ("static", "calibration"): [1], ("static", "heldout"): [0],
}


class MemberHeapCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 30)
        self.assertEqual(len({r["id"] for r in rows}), 30)
        self.assertEqual(len({r["files"][r["file"]] for r in rows}), 30)
        for family, split in product(("member", "outer", "static"), ("calibration", "heldout")):
            part = [r for r in rows if (r["family"], r["split"]) == (family, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"must": 1, "may": 1, "distinct": 1, "unknown": 2})
            for row in part:
                labels = {"must": [0, 1], "may": _MAY[family, split], "distinct": [], "unknown": None}
                self.assertEqual(row["equalRows"], labels[row["expected"]], row["id"])

    def test_visible_locals_and_bytes(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertEqual(set(row["files"]), {"Scene.java", "Ink.java"})
                self.assertEqual(row["file"], "Scene.java")
                data = row["files"][row["file"]].encode("utf-8")
                start, end = row["start"], row["end"]
                self.assertEqual(data[start:end], b"Ink sample = right;")
                self.assertEqual(data[end:], b"\n    }\n}\n")
                prefix = data[:start]
                self.assertEqual(prefix.count(b"Ink left = "), 1)
                self.assertEqual(prefix.count(b"Ink right = "), 1)
                self.assertEqual(prefix.count(b"paint(boolean turn)"), 1)
                self.assertNotIn(b"null", prefix)
                if row["expected"] == "unknown":
                    continue
                self.assertEqual(prefix.count(b"new Ink()"), 2)
                if row["family"] == "member":
                    self.assertNotIn(b"static void paint", prefix)
                    self.assertIn(b"new Brush(", prefix)
                elif row["family"] == "outer":
                    self.assertIn(b"a.new Brush()", prefix)
                    self.assertIn(b"b.new Brush()", prefix)
                else:
                    self.assertIn(b"static Ink ink;", prefix)
                    self.assertIn(b"static void paint", prefix)
