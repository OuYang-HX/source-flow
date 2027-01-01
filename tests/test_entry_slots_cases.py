"""Mechanical checks on inert drawings, independent of the analysis."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.entry_slots_cases import cases


_LANGS = "java javascript typescript tsx arkts python go c cpp rust".split()
_ROLES = {"card": ("showCard", 1, 5), "journal": ("noteColor", 6, 2)}
_MASKS = {
    ("calibration", "card"): {
        "portrait": [1, 4], "tinted-edge": [2, 5], "hidden-center": [4, 2],
        "plain-border": [0, 6], "borrowed-ink": None, "unsigned-card": None,
    },
    ("calibration", "journal"): {
        "color-line": [2], "mixed-wash": [5], "margin-dots": [1],
        "fixed-swatch": [0], "borrowed-dye": None, "unsigned-page": None,
    },
    ("heldout", "card"): {
        "paired-shades": [3, 4], "mounted-frame": [6, 1], "unused-tint": [2, 0],
        "rotated-frame": [4, 2], "borrowed-rim": None, "neighbor-card": None,
    },
    ("heldout", "journal"): {
        "two-pigments": [6], "turned-page": [4], "unused-dye": [1],
        "mounted-page": [1], "borrowed-tone": None, "neighbor-page": None,
    },
}


class EntrySlotCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 240)
        for field in ("source", "id"):
            self.assertEqual(len({r[field] for r in rows}), 240)
        for lang, (split, model) in product(_LANGS, _MASKS):
            part = [r for r in rows if (r["language"], r["split"], r["model"])
                    == (lang, split, model)]
            self.assertEqual({r["family"]: r["dependencies"] for r in part}, _MASKS[split, model])
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_roles(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                _, inputs, outputs = _ROLES[row["model"]]
                self.assertEqual((row["entry"], row["inputMask"], row["outputMask"]),
                                 ("sketch", inputs, outputs))
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                    continue
                self.assertEqual(len(deps), outputs.bit_count())
                self.assertTrue(all(mask in range(8) for mask in deps))
                label = "present" if any(mask & inputs for mask in deps) else "absent"
                self.assertEqual((row["expected"], row["group"]), (label, "regular"))

    def test_call_bytes(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode()
                prefix = (_ROLES[row["model"]][0] + "(").encode()
                start, end = row["start"], row["end"]
                self.assertEqual(data.count(prefix), 2)
                self.assertEqual(start, data.rindex(prefix))
                self.assertIn(data[end:end + 1], (b";", b"\n"))
                self.assertEqual(data[end - 1:end], b")")
                depth = commas = 0
                for char in data[start + len(prefix):end - 1].decode():
                    if char == "," and depth == 0:
                        commas += 1
                    depth += (char == "(") - (char == ")")
                    self.assertGreaterEqual(depth, 0)
                self.assertEqual((depth, commas), (0, 2))
