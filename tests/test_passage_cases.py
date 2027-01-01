"""Check fixture contracts independently of any C++ analysis implementation."""

import re
import unittest
from collections import Counter

from evaluation.quality.passage_cases import cases


class PassageCasesTest(unittest.TestCase):
    def test_denominators(self):
        rows = cases()
        self.assertEqual(len(rows), 44)
        for field in ("id", "source"):
            self.assertEqual(len({row[field] for row in rows}), 44)
        families = {}
        for split in ("calibration", "heldout"):
            subset = [row for row in rows if row["split"] == split]
            self.assertEqual(Counter((row["group"], row["expected"]) for row in subset), {
                ("regular", "parameter-component"): 8,
                ("regular", "literal-only"): 8,
                ("protection", "unknown"): 6,
            })
            families[split] = {row["family"] for row in subset}
            self.assertEqual(len(families[split]), 14)
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))

    def test_byte_ranges(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                self.assertEqual((row["file"], row["language"]), ("Drawing.cpp", "cpp"))
                data = row["source"].encode("utf-8")
                self.assertNotRegex(data, rb"FEED|\[|\]")
                calls = list(re.finditer(rb"\bmark\((ink)\);", data))
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0].span(1), (row["start"], row["end"]))
                width = re.search(rb"render\(int (width),", data).span(1)
                numbers = {m.span() for m in re.finditer(rb"\b[0-9]+\b", data)}
                spans = [tuple(pair) for pair in row["leaves"]]
                self.assertEqual(spans, sorted(set(spans)))
                self.assertTrue(set(spans) <= numbers | {width})
                self.assertEqual(width in spans, row["expected"] == "parameter-component")
                self.assertEqual(bool(spans), row["group"] == "regular")
                if row["expected"] == "literal-only":
                    self.assertIn(b"7", [data[a:b] for a, b in spans])
