"""Mechanical checks on the drawing cards and their manually assigned permissions."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.channel_map_cases import cases


_LANGS = "java javascript typescript tsx arkts python go c cpp rust".split()
_DISPLAYS = {
    "gallery": ("hangTriptych", [1, 2, 4], [3, 6, 5]),
    "board": ("shareBoard", [7, 5, 4], [7, 5, 4]),
    "trace": ("paintNote", [0, 1, 6], [0, 1, 6]),
}


class ChannelMapCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 360)
        self.assertEqual(len({r["id"] for r in rows}), 360)
        for lang in _LANGS:
            local = [r for r in rows if r["language"] == lang]
            self.assertEqual(len({r["source"].split("\n", 1)[1] for r in local}), 36)
            for model, split in product(_DISPLAYS, ("calibration", "heldout")):
                part = [r for r in local if (r["model"], r["split"]) == (model, split)]
                self.assertEqual(len({r["family"] for r in part}), 6)
                self.assertEqual(Counter(r["expected"] for r in part),
                                 {"present": 2, "absent": 2, "unknown": 2})

    def test_permissions(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                _, allow, baseline = _DISPLAYS[row["model"]]
                self.assertEqual((row["entry"], row["allow"], row["baseline"]),
                                 ("sketch", allow, baseline))
                self.assertNotIn("inputMask", row)
                self.assertNotIn("outputMask", row)
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                    continue
                self.assertEqual(len(deps), 3)
                self.assertTrue(all(mask in range(8) for mask in deps))
                outside = [d & ~a for d, a in zip(deps, allow)]
                label = "present" if any(outside) else "absent"
                self.assertEqual((row["expected"], row["group"]), (label, "regular"))
                if row["model"] == "gallery":
                    for needed, permitted, original in zip(deps, allow, baseline):
                        self.assertNotEqual(original, permitted)
                        self.assertEqual((needed | permitted) & ~original, 0)

    def test_three_position_call(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode()
                prefix = (_DISPLAYS[row["model"]][0] + "(").encode()
                start, end = row["start"], row["end"]
                self.assertEqual(data.count(prefix), 2)
                self.assertEqual(start, data.rindex(prefix))
                self.assertEqual(data[start:end], data[start:].splitlines()[0].removesuffix(b";"))
                self.assertEqual(data[end - 1:end], b")")
                depth = commas = 0
                for char in data[start + len(prefix):end - 1].decode():
                    if char == "," and depth == 0:
                        commas += 1
                    depth += (char == "(") - (char == ")")
                    self.assertGreaterEqual(depth, 0)
                self.assertEqual((depth, commas), (0, 2))
