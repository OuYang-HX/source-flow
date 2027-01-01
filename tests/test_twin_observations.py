"""Independent label and byte-position checks on inert studio calls."""

import re
import unittest
from collections import Counter
from itertools import product

from evaluation.quality.twin_observations import cases


_LANGS = "java javascript typescript tsx arkts python go c cpp rust".split()
# Expected label, merged arms, selected call ordinal, selected argument.
_LABELS = {
    "twin-ink": ("present", True, 1, "x"),
    "two-dots": ("present", False, 1, "4"),
    "twin-wash": ("absent", True, 0, "y"),
    "open-border": ("absent", False, 0, "5"),
    "turning-wheel": ("unknown", False, 0, "3"),
    "borrowed-ink": ("unknown", False, 1, "2"),
    "outer-frame": ("present", True, 0, "3"),
    "twin-stroke": ("present", True, 0, "x"),
    "matched-frame": ("absent", True, 1, "7"),
    "open-stripe": ("absent", False, 1, "8"),
    "turning-brush": ("unknown", False, 0, "4"),
    "borrowed-paint": ("unknown", False, 0, "3"),
}


class TwinObservationsTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 120)
        for field in ("source", "id"):
            self.assertEqual(len({r[field] for r in rows}), 120)
        for lang, split in product(_LANGS, ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["split"]) == (lang, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})
            self.assertEqual({r["paired"] for r in part if r["expected"] == "absent"}, {False, True})
        self.assertEqual(Counter(r["family"] for r in rows), {family: 10 for family in _LABELS})

    def test_selection_and_labels(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                expected, paired, ordinal, arg = _LABELS[row["family"]]
                self.assertEqual(row["expected"], expected)
                self.assertIs(row["paired"], paired)
                data = row["source"].encode("utf-8")
                calls = list(re.finditer(rb"draw\([xy0-9]\)", data))
                self.assertEqual((row["start"], row["end"]), calls[ordinal].span())
                self.assertEqual(calls[ordinal].group(), f"draw({arg})".encode())
                self.assertEqual(paired, len(calls) == 2 and calls[0].group() == calls[1].group())
                if ordinal:
                    self.assertIn(b"else", data[calls[0].end():row["start"]])
