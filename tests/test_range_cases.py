import unittest
from collections import Counter

from evaluation.quality.range_cases import cases


class RangeCasesTest(unittest.TestCase):
    def test_inventory_and_selection(self):
        data = cases()
        self.assertEqual(len(data), 32)
        self.assertEqual(len({case["id"] for case in data}), 32)
        for case in data:
            source = case["source"].encode("utf-8")
            self.assertEqual(case["start"], source.rindex(b"FROM art") + 5)
            self.assertEqual(source[case["start"]:case["end"]], b"art")
            self.assertEqual((case["file"], case["language"]), ("Art.sql", "sql"))
            if case["group"] == "protection":
                self.assertEqual(case["expected"], "unknown")
                self.assertIsNone(case["rows"])
                self.assertIsNone(case["visits"])
        for split, limit in (("calibration", 20000), ("heldout", 100000)):
            subset = [case for case in data if case["split"] == split]
            self.assertEqual({case["maximumRows"] for case in subset}, {limit})
            self.assertEqual(Counter(case["expected"] for case in subset),
                             {"within-limit": 6, "over-limit": 6, "unknown": 4})

    def test_hand_counts_in_distinct_tuples(self):
        counts = {
            "calibration": {
                "point": (1, 1), "threshold": (10, 10), "suffix": (4, 4),
                "overlap": (10, 13), "empty": (0, 0), "edge": (10, 10),
                "residual": (20, 20), "bounded": (20, 20), "disjoint": (20, 20),
                "partial": (40, 50), "one-extra": (11, 11), "contained": (50, 52),
            },
            "heldout": {
                "deep": (8, 8), "threshold": (50, 50), "gap-empty": (10, 10),
                "overlap": (50, 70), "middle": (40, 40), "islands": (50, 50),
                "gap": (100, 100), "residual": (200, 200), "bounded": (60, 60),
                "partial": (60, 80), "one-extra": (51, 51), "contained": (300, 301),
            },
        }
        for case in cases():
            if case["group"] == "regular":
                with self.subTest(case=case["id"]):
                    rows, visits = counts[case["split"]][case["family"]]
                    self.assertEqual(case["rows"], rows * 2000)
                    self.assertEqual(case["visits"], visits * 2000)
                    expected = "over-limit" if rows * 2000 > case["maximumRows"] else "within-limit"
                    self.assertEqual(case["expected"], expected)
