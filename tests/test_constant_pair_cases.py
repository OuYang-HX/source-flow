"""Static inventory and selection checks for drawing revisions."""

from collections import Counter
from itertools import product
import unittest

from evaluation.quality.constant_pair_cases import cases


class ConstantPairCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 84)
        self.assertEqual(len({r["id"] for r in rows}), 84)
        self.assertEqual(len({(r["before"], r["after"]) for r in rows}), 84)
        for ext, split in product(("java", "js", "ts", "tsx", "ets", "py", "go"),
                                  ("calibration", "holdout")):
            labels = Counter(r["expected"] for r in rows
                             if r["file"].endswith("." + ext) and r["split"] == split)
            self.assertEqual(labels, {"equal": 2, "changed": 2, None: 2})

    def test_argument_in_each_revision(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                self.assertEqual(set(row), {"id", "split", "file", "before", "after", "target", "expected"})
                self.assertNotEqual(row["before"], row["after"])
                target = row["target"].encode()
                self.assertTrue(target)
                for side in ("before", "after"):
                    raw = row[side].encode()
                    call = b"draw(" + target + b")"
                    self.assertEqual(raw.count(call), 1)
                    self.assertEqual(raw.count(b"draw("), 2)
                    start = raw.index(call) + 5
                    self.assertEqual(raw[start:start + len(target)], target)
                    self.assertEqual(raw[start - 12:start], b"return draw(")
                    self.assertGreater(start, len(raw[:start].decode()))
