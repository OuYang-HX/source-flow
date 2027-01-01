"""Check hand-written sign tables and source annotations without running snippets."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.choice_slots_cases import OUTCOMES, cases


_LANGS = "java javascript typescript tsx arkts python go c cpp rust".split()
_SIGNS = tuple(product((-1, 1), repeat=3))


class ChoiceSlotCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 120)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 120)
        for lang, split in product(_LANGS, ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["split"]) == (lang, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})
            self.assertEqual(len({r["family"] for r in part}), 6)

    def test_single_parameter_changes(self):
        rows = cases()
        self.assertEqual({r["family"] for r in rows if r["group"] == "regular"},
                         set(OUTCOMES))
        for row in rows:
            with self.subTest(drawing=row["id"]):
                self.assertEqual((row["model"], row["entry"], row["inputMask"],
                                  row["outputMask"]), ("reply", "sketch", 1, 2))
                if row["family"] not in OUTCOMES:
                    self.assertEqual((row["expected"], row["group"], row["dependencies"]),
                                     ("unknown", "protection", None))
                    continue
                shades = OUTCOMES[row["family"]]
                self.assertEqual(len(shades), 8)
                self.assertGreater(len(set(shades)), 1)
                table = dict(zip(_SIGNS, shades))
                mask = 0
                for axis in range(3):
                    for point in _SIGNS:
                        other = list(point)
                        other[axis] *= -1
                        if table[point] != table[tuple(other)]:
                            mask |= 1 << axis
                            break
                self.assertEqual(row["dependencies"], [mask])
                self.assertEqual(row["group"], "regular")
                self.assertEqual(row["expected"], "present" if mask & 1 else "absent")

    def test_rendered_calls(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode()
                call = b"replyTile(x, shade, z)"
                self.assertEqual(data.count(call), 1)
                self.assertEqual(data[row["start"]:row["end"]], call)
                self.assertIn(data[row["end"]:row["end"] + 1], (b";", b"\n"))
                self.assertEqual(b"sketch(" in data, row["family"] != "unsigned-tile")
                if row["group"] == "regular":
                    self.assertGreaterEqual(data.count(b"shade = ") + data.count(b"shade := "), 2)
                    for line in row["source"].splitlines():
                        if "shade =" in line or "shade :=" in line:
                            self.assertTrue(line.split("=")[1].strip(" ;").isdigit())
