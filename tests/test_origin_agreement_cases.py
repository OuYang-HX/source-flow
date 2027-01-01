"""Check only the independent drawing inventory, categories and selections."""

from collections import Counter
from itertools import product
import unittest

from evaluation.quality.origin_agreement_cases import cases


_LANGUAGES = "java javascript typescript tsx arkts python go c cpp rust".split()


class OriginAgreementCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 160)
        for field in ("id", "source", "file"):
            self.assertEqual(len({r[field] for r in rows}), 160)
        for lang, split in product(_LANGUAGES, ("calibration", "heldout")):
            part = [r for r in rows if r["language"] == lang and r["split"] == split]
            self.assertEqual(len({r["family"] for r in part}), 8)
            self.assertEqual(Counter((r["group"], r["keep"]) for r in part),
                             {("regular", False): 3, ("regular", True): 3, ("guard", True): 2})
        groups = {(r["family"], r["split"], r["group"], r["keep"]) for r in rows}
        self.assertEqual(len(groups), 16)

    def test_byte_ranges(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                self.assertIs(type(row["keep"]), bool)
                data = row["source"].encode()
                start, end = row["start"], row["end"]
                left, right = row["argStart"], row["argEnd"]
                self.assertTrue(0 < start < left < right < end < len(data))
                self.assertEqual(start, data.index(b"return draw(") + len(b"return "))
                self.assertEqual(data[start:left], b"draw(")
                self.assertEqual(data[right:end], b")")
                self.assertIn(data[end:end + 1], (b";", b"\n"))
                argument = data[left:right].decode()
                self.assertEqual(argument, argument.strip())
                self.assertNotIn("@", argument)
                self.assertNotIn("\n", argument)
