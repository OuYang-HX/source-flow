"""Mechanical checks on the classroom value-copy annotations."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.native_cards_cases import cases


_LANGS = {"c": "c", "cpp": "cpp", "rust": "rs"}
_CALLS = {"notice": "notifyInk", "debug": "debugInk", "error": "showError", "card": "publicCard"}
_MASKS = {
    "red-line": 1, "tinted-line": 5, "blue-line": 2, "plain-line": 0,
    "old-proof": 1, "untouched-proof": 1, "repainted-proof": 2, "late-proof": 4,
    "early-swatch": 1, "paired-swatch": 3, "late-swatch": 4, "plain-swatch": 2,
    "old-pair": 5, "saved-pair": 3, "blue-pair": 6, "public-pair": 2,
    "first-report": 1, "second-report": 1, "blue-report": 2, "revised-report": 4,
    "early-report": 1, "forwarded-report": 1, "clean-report": 4, "late-report": 2,
    "paired-panel": 3, "tinted-panel": 5, "blank-panel": 0, "mixed-panel": 6,
    "archived-panel": 5, "relayed-panel": 3, "repainted-panel": 6, "untouched-panel": 2,
}


class NativeCardsCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 144)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 144)
        for lang, model, split in product(_LANGS, _CALLS, ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["model"], r["split"]) == (lang, model, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})
        self.assertEqual(Counter(r["family"] for r in rows if r["group"] == "regular"),
                         {name: 3 for name in _MASKS})

    def test_labels(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                self.assertEqual(row["file"], "Sketch." + _LANGS[row["language"]])
                self.assertEqual((row["entry"], row["storage"], row["inputMask"], row["outputMask"]),
                                 ("sketch", "fields", 1, 1))
                mask = _MASKS.get(row["family"])
                if mask is None:
                    self.assertEqual((row["expected"], row["group"], row["dependencies"]),
                                     ("unknown", "protection", None))
                    continue
                self.assertEqual(row["dependencies"], [mask])
                self.assertEqual(row["expected"], "present" if mask & 1 else "absent")
                self.assertIn("sketch(", row["source"])
                if row["language"] == "rust":
                    self.assertIn("#[derive(Clone, Copy)]", row["source"])
                    self.assertIn("Paint { red: x, blue: y }", row["source"])
                else:
                    self.assertIn("Paint pad = {x, y};", row["source"])

    def test_observation_bytes(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode("utf-8")
                prefix = (_CALLS[row["model"]] + "(").encode()
                start, end = row["start"], row["end"]
                self.assertEqual(data.count(prefix), 2)
                self.assertEqual(start, data.rindex(prefix))
                self.assertEqual(end, data.index(b";", start))
                self.assertRegex(data[start + len(prefix):end], rb"^[^(),\n]+\)$")
                if row["model"] in ("error", "card"):
                    self.assertIn(b"item.", data[start:end])
                    self.assertLess(data.index(b"report("), start)
                    self.assertEqual(data.count(b"report("), 2)
                else:
                    self.assertNotIn(b"report(", data)
