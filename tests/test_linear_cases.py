"""Check the annotations without evaluating any source text."""

import re
import unittest
from collections import Counter

from evaluation.quality.linear_cases import cases


class LinearCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 200)
        self.assertEqual(len({r["id"] for r in rows}), 200)
        families = {}
        for split in ("calibration", "heldout"):
            part = [r for r in rows if r["split"] == split]
            families[split] = {r["family"] for r in part}
            self.assertEqual(len(families[split]), 10)
            for lang in "java javascript typescript tsx arkts python go c cpp rust".split():
                subset = [r for r in part if r["language"] == lang]
                self.assertEqual({r["family"] for r in subset}, families[split])
                counts = Counter()
                for row in subset:
                    if row["group"] == "protection":
                        self.assertIsNone(row["expected"])
                        counts["unknown"] += 1
                        continue
                    self.assertEqual(row["group"], "regular")
                    lo, hi = row["expected"]
                    self.assertLessEqual(lo, hi)
                    left, right = row["allowed"]
                    below, above = left - lo, hi - right
                    self.assertLessEqual(min(below, above), 0)
                    delta = max(below, above)
                    if delta == 1:
                        counts["low" if below == 1 else "high"] += 1
                    else:
                        counts["inside" if delta <= 0 else "far"] += 1
                self.assertEqual(counts, dict(inside=4, low=1, high=1, far=2, unknown=2))
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))

    def test_byte_ranges(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                data = row["source"].encode()
                matches = list(re.finditer(rb"(?m)^ +draw\((.+)\);?$", data))
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0].span(1), (row["start"], row["end"]))

    def test_paired_inputs(self):
        pairs = {
            "paired-gap": (["2, 1", "6, 4"], [2, 3]),
            "reverse-track": (["1, 4", "5, 2"], [-8, 2]),
            "aligned-dots": (["2, 8", "8, 5"], [18, 18]),
            "corner-pins": (["2, 2", "7, 7"], [6, 21]),
        }
        for row in cases():
            calls = re.findall(r"(?m)^ +paint\((.+)\);?$", row["source"])
            if row["family"] in pairs:
                self.assertEqual((calls, row["expected"]), pairs[row["family"]])
            else:
                self.assertEqual(calls, [])

    def test_open_extrema(self):
        # Independently reduced coefficients of x, y and the constant term.
        forms = {
            "edge-offset": (3, 0, -2), "shared-origin": (0, 0, 5),
            "mirror-stroke": (-2, 0, 16), "grid-edge": (2, 1, -1),
            "inset-line": (2, 0, -3), "wide-tile": (4, 0, 3),
            "folded-edge": (2, 1, -6), "matched-ticks": (1, 0, 4),
            "framed-mark": (2, 0, 2), "shifted-axis": (-1, 1, 5),
            "double-band": (2, 2, 1), "moving-rim": (-3, 0, 10),
        }
        for row in cases():
            if row["family"] in forms:
                a, b, c = forms[row["family"]]
                bounds = row["parameter"]
                corners = [a * x + b * y + c for x in bounds for y in bounds]
                self.assertEqual(row["expected"], [min(corners), max(corners)], row["id"])
