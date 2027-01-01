"""Mechanical checks on the SQL annotations. No SQL execution or analyzer."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.column_pass_cases import cases


_ROLES = {"card": (1, 5, 3), "journal": (6, 2, 3), "redact": (1, 1, 1)}
_MASKS = {
    ("calibration", "card"): {
        "outer-panels": [1, 4], "border-mix": [6, 3], "private-center": [2, 4],
        "plain-corner": [0, 6], "opaque-border": None, "opaque-corner": None,
    },
    ("heldout", "card"): {
        "rotated-panels": [4, 3], "paired-trims": [5, 7], "turned-center": [4, 2],
        "split-border": [6, 0], "unlisted-trim": None, "duplicate-rim": None,
    },
    ("calibration", "journal"): {
        "middle-note": [2], "mixed-note": [5], "fixed-note": [0], "scaled-note": [1],
        "opaque-note": None, "opaque-line": None,
    },
    ("heldout", "journal"): {
        "layered-note": [7], "renamed-note": [4], "side-notes": [1], "empty-note": [0],
        "unlisted-note": None, "duplicate-note": None,
    },
    ("calibration", "redact"): {
        "unchanged": [1], "cancelled": [3], "blank": [0], "public-blend": [6],
        "opaque-eraser": None, "opaque-palette": None,
    },
    ("heldout", "redact"): {
        "restored-color": [5], "zero-factor": [1], "replaced-color": [4], "second-wash": [2],
        "unlisted-wash": None, "duplicate-color": None,
    },
}


class ColumnPassCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 36)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 36)
        for split, model in product(("calibration", "heldout"), _ROLES):
            part = [r for r in rows if (r["split"], r["model"]) == (split, model)]
            self.assertEqual({r["family"]: r["dependencies"] for r in part}, _MASKS[split, model])
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_roles(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                inputs, outputs, _ = _ROLES[row["model"]]
                self.assertEqual((row["language"], row["file"], row["entry"]),
                                 ("sql", "Sketch.sql", "swatch"))
                self.assertEqual((row["inputMask"], row["outputMask"]), (inputs, outputs))
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                    continue
                self.assertEqual(len(deps), outputs.bit_count())
                expected = "present" if any(mask & inputs for mask in deps) else "absent"
                self.assertEqual((row["expected"], row["group"]), (expected, "regular"))

    def test_statement_and_projection(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode()
                self.assertEqual(data.count(b";"), 1)
                self.assertEqual(row["start"], data.index(b"\n") + 1)
                self.assertEqual(row["end"], data.index(b";"))
                statement = data[row["start"]:row["end"]].decode("ascii")
                self.assertTrue(statement.startswith(("WITH ", "SELECT ")))
                self.assertEqual(statement.count("swatch(x, y, z)"), 1)
                # Each outer SELECT begins a line. Nested SELECTs follow an opening parenthesis.
                projection = statement.splitlines()[-1].split(" FROM ", 1)[0]
                self.assertTrue(projection.startswith("SELECT "))
                depth, columns = 0, 1
                for char in projection:
                    if char == "," and depth == 0:
                        columns += 1
                    depth += (char == "(") - (char == ")")
                    self.assertGreaterEqual(depth, 0)
                self.assertEqual((depth, columns), (0, _ROLES[row["model"]][2]))
