"""Check drawing annotations without executing any source snippet."""

import re
import unittest
from collections import Counter
from itertools import product

from evaluation.quality.repaint_cases import cases


_LANGS = "java javascript typescript tsx arkts python go c cpp rust".split()
# Closed forms independently check each handwritten eight-row table.
_VALUES = {
    "raised-flag": lambda x, y, z: 2 * y + (1 - y) * x,
    "side-mark": lambda x, y, z: 3 if z else (x if y else 2),
    "restored-wash": lambda x, y, z: z,
    "open-wash": lambda x, y, z: 2 if z else y,
    "three-banners": lambda x, y, z: 4 if z else (3 if y else 1 + x),
    "swapped-banner": lambda x, y, z: 2 if y else (1 - x) * z,
    "reset-banner": lambda x, y, z: 3 * y,
    "public-banner": lambda x, y, z: 1 if y else 3 * z,
    "brush-lift": lambda x, y, z: 2 if z else 1 + 2 * x,
    "brush-tap": lambda x, y, z: 3 if y else z * (1 + x),
    "matched-tap": lambda x, y, z: y + z,
    "shared-tap": lambda x, y, z: (1 - y) * (1 + z),
    "middle-stroke": lambda x, y, z: 3 if z else (2 if x else y),
    "short-stroke": lambda x, y, z: 0 if y else (x if z else 2),
    "matched-stroke": lambda x, y, z: 2 * z,
    "common-stroke": lambda x, y, z: 3 if y else z,
}


class RepaintCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 240)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 240)
        self.assertEqual(len({r["family"] for r in rows}), 24)
        for lang, model, split in product(_LANGS, ("signal", "edition"), ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["model"], r["split"])
                    == (lang, model, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"changes": 2, "stable": 2, "unknown": 2})
            self.assertEqual(len({r["family"] for r in part}), 6)

    def test_tables(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                table = row["table"]
                if row["family"] not in _VALUES:
                    self.assertEqual((row["expected"], row["group"], table),
                                     ("unknown", "protection", None))
                    continue
                formula = _VALUES[row["family"]]
                self.assertEqual(table, [[formula(*p)] for p in product((0, 1), repeat=3)])
                self.assertEqual(row["group"], "regular")
                self.assertEqual(row["expected"], "changes" if table[:4] != table[4:] else "stable")

    def test_sequential_writes_and_call(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                self.assertEqual((row["entry"], row["storage"], row["inputMask"], row["outputMask"]),
                                 ("sketch", "indexed", 1, 1))
                source = row["source"]
                tests = re.findall(r"^( +)if ", source, re.MULTILINE)
                self.assertIn(len(tests), (2, 3))
                self.assertEqual(len(set(tests)), 1)
                self.assertNotIn("else", source.rsplit("if ", 1)[1])
                if row["group"] == "regular":
                    self.assertEqual(source.count("a[0] = "), len(tests) + source.count("else"))
                data = source.encode("utf-8")
                call = b"showMotion(a[0])"
                self.assertEqual(data.count(call), 1)
                self.assertEqual(row["start"], data.index(call))
                self.assertEqual(data[row["start"]:row["end"]], call)
                self.assertIn(data[row["end"]:row["end"] + 1], (b";", b"\n"))
