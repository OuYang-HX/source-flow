"""Structural checks only. Source strings are never executed."""

import re
import unittest
from collections import Counter

from evaluation.quality.helper_local_cases import cases


class HelperLocalCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 160)
        self.assertEqual(len({r["id"] for r in rows}), 160)
        families = {}
        for split in ("calibration", "heldout"):
            part = [r for r in rows if r["split"] == split]
            families[split] = {r["family"] for r in part}
            self.assertEqual(len(families[split]), 8)
            for language in "java javascript typescript tsx arkts python go c cpp rust".split():
                subset = [r for r in part if r["language"] == language]
                self.assertEqual({r["family"] for r in subset}, families[split])
                self.assertEqual(Counter((r["group"], r["expected"]) for r in subset), {
                    ("regular", "literal-only"): 3,
                    ("regular", "parameter-component"): 3,
                    ("protection", "unknown"): 2,
                })
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))

    def test_byte_ranges(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                data = row["source"].encode("utf-8")
                start, end = row["start"], row["end"]
                self.assertEqual(data[start - 5:start], b"draw(")
                self.assertRegex(data[start:end], rb"^[a-z]+(?:\([^()]*\))?$")
                self.assertIn(data[end:].splitlines()[0], (b")", b");"))
                spans = row["leaves"]
                if row["group"] == "protection":
                    self.assertEqual(spans, [])
                    continue
                self.assertEqual(list(map(tuple, spans)), sorted(set(map(tuple, spans))))
                params = []
                numbers = []
                for a, b in spans:
                    token = data[a:b]
                    if token.isdigit():
                        numbers.append(token)
                    else:
                        self.assertRegex(token, rb"^[a-z]+$")
                        self.assertIn(b"paint(", data[:a].splitlines()[-1])
                        params.append(token)
                self.assertEqual(numbers, re.findall(rb"(?<!\w)\d+(?!\w)", data))
                self.assertEqual(bool(params), row["expected"] == "parameter-component")

    def test_repeated_arguments_and_distinct_equal_literals(self):
        rows = {r["family"]: r for r in cases() if r["language"] == "python"}
        for family, expected in [
            ("paired-ticks", ["2", "distance"]),
            ("diagonal-mark", ["8", "5", "5", "2"]),
            ("panel-corner", ["3", "7", "1", "column", "baseline", "2"]),
        ]:
            row = rows[family]
            data = row["source"].encode()
            self.assertEqual([data[a:b].decode() for a, b in row["leaves"]], expected)
