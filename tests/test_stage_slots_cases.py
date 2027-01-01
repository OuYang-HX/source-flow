"""Check the classroom truth tables without interpreting the source snippets."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.stage_slots_cases import cases


_LANGS = "java javascript typescript tsx arkts python go".split()
_CALLS = {"motion": (1, b"showMotion(a[0])"), "steps": (3, b"showSteps(a[0], a[1])")}
# Independent arithmetic checks on the eight observations, ordered with z fastest.
_FORMULAS = {
    "lift": (1, lambda x, y, z: [1 + x]),
    "side-brush": (7, lambda x, y, z: [z + y * (x - z)]),
    "same-height": (3, lambda x, y, z: [1 + y]),
    "open-palette": (6, lambda x, y, z: [2 + y * (z - 2)]),
    "high-arc": (5, lambda x, y, z: [z * (1 + x)]),
    "select-arc": (7, lambda x, y, z: [z + x * (y - z)]),
    "double-arc": (5, lambda x, y, z: [2 * z]),
    "open-arc": (6, lambda x, y, z: [y + z * (3 - y)]),
    "reverse": (1, lambda x, y, z: [1 + x, 2 - x]),
    "split-turn": (3, lambda x, y, z: [1 - y * (1 - x), 1 + y * (1 - x)]),
    "same-beat": (5, lambda x, y, z: [1 + z, 2 - z]),
    "open-turn": (4, lambda x, y, z: [2 * z, 2 - 2 * z]),
    "paired-strokes": (7, lambda x, y, z: [z + x * (y - z), 3 - z - x * (y - z)]),
    "long-stroke": (5, lambda x, y, z: [1 + x * (1 - z), 3 - x * (1 - z)]),
    "double-stroke": (3, lambda x, y, z: [2 * y, 2 - 2 * y]),
    "open-stroke": (6, lambda x, y, z: [1 - y * (1 - z), y * (1 - z)]),
}


class StageSlotsCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 168)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 168)
        for lang, split, model in product(_LANGS, ("calibration", "heldout"), _CALLS):
            part = [r for r in rows if (r["language"], r["split"], r["model"])
                    == (lang, split, model)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"changes": 2, "stable": 2, "unknown": 2})
            self.assertEqual({bool(r["dependencies"][0] & 1) for r in part
                              if r["expected"] == "stable"}, {False, True})
        self.assertEqual(Counter(r["family"] for r in rows if r["group"] == "regular"),
                         {family: 7 for family in _FORMULAS})

    def test_observations(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                table = row["table"]
                if row["expected"] == "unknown":
                    self.assertEqual((row["group"], table, row["dependencies"]),
                                     ("protection", None, None))
                    continue
                self.assertEqual(row["group"], "regular")
                mask, formula = _FORMULAS[row["family"]]
                self.assertEqual(row["dependencies"], [mask] * row["outputMask"].bit_count())
                self.assertEqual(table, [formula(*p) for p in product((0, 1), repeat=3)])
                self.assertEqual(row["expected"], "changes" if table[:4] != table[4:] else "stable")
                if row["model"] == "steps":
                    for first, second in zip(table[:4], table[4:]):
                        self.assertEqual(sum(first), sum(second))

    def test_roles_and_bytes(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                mask, call = _CALLS[row["model"]]
                self.assertEqual((row["entry"], row["storage"], row["inputMask"], row["outputMask"]),
                                 ("sketch", "indexed", 1, mask))
                data = row["source"].encode("utf-8")
                self.assertEqual(data.count(b"if "), 1)
                self.assertEqual(data.count(call), 1)
                self.assertEqual(row["start"], data.index(call))
                self.assertEqual(data[row["start"]:row["end"]], call)
                self.assertIn(data[row["end"]:row["end"] + 1], (b";", b"\n"))
