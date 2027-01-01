"""Check the printed exercises and their labels without running any sample."""
from collections import Counter
from itertools import product
import unittest

from evaluation.quality.paint_helper_cases import cases


_ARGUMENTS = {
    "append": 'joinInk(x, "墨")',
    "reverse": "ink",
    "ignore-last": 'baseInk("金", x)',
    "ignore-first": "ink",
    "night-only": "ink",
    "missing-local": 'shade(x, "粉")',
    "missing-return": "ink",
    "rewrite": 'wash(x, "砂")',
    "repeat": "ink",
    "forward": 'frame(x, "景")',
    "drop-inner": 'topInk(joinInk(x, "枝"), "纸")',
    "drop-forwarded": "ink",
    "day-only": 'topInk("光", x)',
    "missing-inner": "ink",
    "missing-chain": 'scene(x, "水")',
    "rewrite-copy": "ink",
}


class PaintHelperCases(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 112)
        for field in ("id", "source"):
            self.assertEqual(len({row[field] for row in rows}), 112)
        languages = "java python javascript typescript tsx arkts go".split()
        counts = {"changes": 2, "stable": 2, "reach-only": 1, "unknown": 3}
        self.assertEqual(
            Counter((r["language"], r["split"], r["expected"]) for r in rows),
            {(lang, split, label): counts[label] for lang, split, label in
             product(languages, ("calibration", "heldout"), counts)},
        )
        self.assertEqual(Counter(r["family"] for r in rows), dict.fromkeys(_ARGUMENTS, 7))

    def test_selection(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                data = row["source"].encode()
                arg = _ARGUMENTS[row["family"]]
                self.assertEqual(data.count(b"tint("), 1)
                self.assertEqual(data[row["start"]:row["end"]].decode(), f"tint({arg})")
                self.assertEqual(data[row["argStart"]:row["argEnd"]].decode(), arg)
                self.assertEqual(row["argStart"], row["start"] + 5)
                self.assertEqual(row["argEnd"], row["end"] - 1)
                self.assertFalse(data[row["end"]:].strip(b"; }\n"))

    def test_label_consistency(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                values = row["outcomes"]
                if row["expected"] == "unknown":
                    self.assertIsNone(values)
                    continue
                self.assertIsInstance(values, list)
                self.assertEqual(len(values), 2)
                if row["expected"] == "reach-only":
                    self.assertEqual(values, ["绘星", None] if row["split"] == "calibration"
                                     else [None, "阳"])
                else:
                    self.assertTrue(all(isinstance(value, str) for value in values))
                    self.assertEqual(values[0] == values[1], row["expected"] == "stable")
