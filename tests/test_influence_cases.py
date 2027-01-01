"""Check the exercise ledger without parsing or executing any example."""
from collections import Counter
from itertools import product
import unittest

from evaluation.quality.influence_cases import cases


class InfluenceCases(unittest.TestCase):
    def test_balance(self):
        rows = cases()
        self.assertEqual(len(rows), 154)
        for field in ("id", "file"):
            self.assertEqual(len({r[field] for r in rows}), len(rows))
        languages = "java javascript typescript tsx arkts python go c cpp rust sql".split()
        for lang, split in product(languages, ("calibration", "heldout")):
            group = [r for r in rows if (r["language"], r["split"]) == (lang, split)]
            with self.subTest(lang=lang, split=split):
                self.assertEqual(len(group), 7)
                counts = Counter((r["mask"], r["expected"]) for r in group
                                 if r["expected"] != "unknown")
                self.assertEqual(counts, Counter(product((1, 2, 3), ("changes", "stable"))))

    def test_selection(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                raw = row["source"].encode()
                start, end = row["start"], row["end"]
                self.assertTrue(0 <= start < end <= len(raw))
                expr = raw[start:end].decode()
                self.assertEqual(expr, expr.strip())
                self.assertLess(expr.index("amber"), expr.index("blue"))
                lang = row["language"]
                if lang == "sql":
                    self.assertEqual(raw[:start], b"SELECT ")
                    self.assertEqual(raw[end:], b" FROM dots;")
                else:
                    prefix = raw[:start].decode()
                    self.assertLess(prefix.index("amber"), prefix.index("blue"))
                    self.assertTrue(prefix.endswith("{ " if lang == "rust" else "return "))
                    endings = {"rust": " }", "python": "", "go": " }", "java": "; } }"}
                    self.assertEqual(raw[end:].decode(), endings.get(lang, "; }"))

    def test_table_labels(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                mask, table = row["mask"], row["outcomes"]
                self.assertIn(mask, (1, 2, 3))
                if row["expected"] == "unknown":
                    self.assertIsNone(table)
                    self.assertIn("mix(", row["source"])
                    continue
                size = 3 if row["language"] == "sql" else 2
                self.assertEqual(len(table), size * size)
                groups = {}
                for index, value in enumerate(table):
                    self.assertTrue(type(value) is bool or (size == 3 and value is None))
                    amber, blue = divmod(index, size)
                    fixed = (None if mask & 1 else amber, None if mask & 2 else blue)
                    groups.setdefault(fixed, set()).add(value)
                changed = any(len(values) > 1 for values in groups.values())
                self.assertEqual(row["expected"], "changes" if changed else "stable")
