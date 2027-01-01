"""Mechanical checks on inert SQL drawing cards and their hand-written labels."""

import re
import unittest
from collections import Counter
from itertools import product

from evaluation.quality.channel_columns_cases import cases
from evaluation.quality.column_pass_cases import cases as earlier_cases


_PERMISSIONS = {
    "gallery": ([1, 2, 4], [3, 6, 5]),
    "board": ([7, 5, 4], [7, 5, 4]),
    "trace": ([0, 1, 6], [0, 1, 6]),
}


def _normalized(row):
    return re.sub(r"--[^\n]*|\s+", "", row["source"]).lower()


class ChannelColumnsCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 36)
        self.assertEqual(len({r["id"] for r in rows}), 36)
        queries = {_normalized(r) for r in rows}
        self.assertEqual(len(queries), 36)
        self.assertTrue(queries.isdisjoint(_normalized(r) for r in earlier_cases()))
        for model, split in product(_PERMISSIONS, ("calibration", "heldout")):
            part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_permissions(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                self.assertEqual((row["language"], row["file"], row["entry"]),
                                 ("sql", "Sketch.sql", "swatch"))
                allow, baseline = _PERMISSIONS[row["model"]]
                self.assertEqual((row["allow"], row["baseline"]), (allow, baseline))
                self.assertNotIn("inputMask", row)
                self.assertNotIn("outputMask", row)
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                    continue
                self.assertEqual(len(deps), 3)
                self.assertTrue(all(d in range(8) for d in deps))
                outside = any(d & ~a for d, a in zip(deps, allow))
                self.assertEqual(row["expected"], "present" if outside else "absent")
                self.assertEqual(row["group"], "regular")
                if row["model"] == "gallery":
                    self.assertTrue(all(d & ~b == 0 for d, b in zip(deps, baseline)))

    def test_statement_and_columns(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode()
                self.assertEqual(data.count(b";"), 1)
                self.assertEqual(row["start"], data.index(b"\n") + 1)
                self.assertEqual(row["end"], data.index(b";"))
                query = data[row["start"]:row["end"]].decode("ascii")
                self.assertTrue(query.startswith(("WITH ", "SELECT ")))
                self.assertEqual(query, query.strip())
                self.assertEqual(query.count("swatch(x, y, z)"), 1)
                projection = query.splitlines()[-1].split(" FROM ", 1)[0]
                self.assertTrue(projection.startswith("SELECT "))
                depth = commas = 0
                for char in projection:
                    if char == "," and depth == 0:
                        commas += 1
                    depth += (char == "(") - (char == ")")
                    self.assertGreaterEqual(depth, 0)
                self.assertEqual((depth, commas), (0, 2))
