"""Check the card inventory and annotations without executing drawing code."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.joint_cases import cases


_LANGS = "java javascript typescript tsx arkts python go c cpp rust".split()
_INVENTORY = {
    ("calibration", "index"): {
        "left-dot": -2, "last-tick": -5, "padded-dot": 1, "paired-marks": 0,
        "area-dot": None, "unseen-edge": None,
    },
    ("calibration", "window"): {
        "long-strip": -4, "short-stroke": -3, "full-band": 0, "framed-band": 1,
        "area-band": None, "unseen-origin": None,
    },
    ("calibration", "storage"): {
        "bare-tiles": -2, "extra-tile": -5, "exact-frame": 0, "paired-trays": 1,
        "tile-grid": None, "unseen-tray": None,
    },
    ("heldout", "index"): {
        "shrinking-row": -8, "shifted-pins": -3, "folded-grid": 2, "nested-ruler": 0,
        "square-row": None, "borrowed-dot": None,
    },
    ("heldout", "window"): {
        "backward-band": -4, "paired-strips": -2, "empty-rim": 0, "matched-panels": 1,
        "square-offset": None, "borrowed-length": None,
    },
    ("heldout", "storage"): {
        "faded-tiles": -3, "narrow-trays": -3, "joined-trays": 2, "nested-frame": 0,
        "square-tray": None, "borrowed-tiles": None,
    },
}


class JointCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 360)
        for field in ("source", "id"):
            self.assertEqual(len({r[field] for r in rows}), 360)
        for lang, (split, model) in product(_LANGS, _INVENTORY):
            part = [r for r in rows if (r["language"], r["split"], r["model"])
                    == (lang, split, model)]
            self.assertEqual({r["family"]: r["margin"] for r in part}, _INVENTORY[split, model])
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})
            for row in part:
                margin = row["margin"]
                self.assertEqual(row["group"], "protection" if margin is None else "regular")
                self.assertEqual(row["expected"], "unknown" if margin is None else
                                 "present" if margin < 0 else "absent")

    def test_whole_call(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                data = row["source"].encode()
                start, end = row["start"], row["end"]
                self.assertEqual(start, data.rindex(b"draw("))
                self.assertIn(data[end:end + 1], (b";", b"\n"))
                call = data[start:end].decode()
                self.assertTrue(call.endswith(")"))
                depth = commas = 0
                for char in call[5:-1]:
                    if char == "," and depth == 0:
                        commas += 1
                    depth += (char == "(") - (char == ")")
                    self.assertGreaterEqual(depth, 0)
                self.assertEqual(depth, 0)
                self.assertEqual(commas, 2 if row["model"] == "window" else 1)
