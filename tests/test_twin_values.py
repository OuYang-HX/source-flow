"""Check the drawings and labels independently of any analysis engine."""

from collections import Counter
from itertools import product
import re
import unittest

from evaluation.quality.twin_values import cases


_LANGS = "java python javascript typescript tsx arkts go rust c cpp".split()


class TwinValuesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 120)
        for key in ("id", "source"):
            self.assertEqual(len({row[key] for row in rows}), 120)
        for lang, split in product(_LANGS, ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["split"]) == (lang, split)]
            self.assertEqual(len({r["family"] for r in part}), 6)
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})
            self.assertEqual(Counter((r["expected"], r["merged"]) for r in part),
                             {("present", True): 1, ("present", False): 1,
                              ("absent", True): 2, ("unknown", False): 2})

    def test_call_bytes(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                data = row["source"].encode()
                start, end = row["start"], row["end"]
                self.assertEqual(data.count(b"draw("), 1)
                self.assertEqual(data[start:end], b"draw(tone)")
                self.assertIn(data[end:end + 1], (b";", b"\n"))

    def test_branches(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                src = row["source"]
                if row["expected"] == "unknown":
                    self.assertRegex(src, r"\b(brush\(x\)|wash\(x\)|while |for )")
                    self.assertIs(row["merged"], False)
                    continue
                self.assertEqual(src.count("else"), 1)
                first, second = re.findall(r"^ +tone = ([xy]|[0-9]+);?$",
                                           src.split("if ", 1)[1], re.MULTILINE)
                self.assertIs(row["merged"], first == second)
                guard = re.search(r"if \(?([xy]) ([<>]) 0", src)
                self.assertIsNotNone(guard)
                name, sign = guard.groups()

                def color(x, y):
                    values = {"x": x, "y": y}
                    test = values[name] > 0 if sign == ">" else values[name] < 0
                    token = first if test else second
                    return int(token) if token.isdigit() else values[token]

                changed = any(color(-1, y) != color(1, y) for y in (-1, 1, 7))
                self.assertEqual(row["expected"], "present" if changed else "absent")
