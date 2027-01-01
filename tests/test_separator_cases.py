"""Check handwritten labels by reading the printed assignments as text."""
from collections import Counter
from itertools import product
import re
import unittest

from evaluation.quality.separator_cases import cases


TOKENS = dict(argument=",", value="=", record="||", line="¶", section="##", expression="+")


def visible(text, token):
    quoted = False
    pos = count = 0
    while pos < len(text):
        if text[pos] == "^":
            pos += 2
        elif text[pos] == "'":
            quoted = not quoted
            pos += 1
        elif not quoted and text.startswith(token, pos):
            count += 1
            pos += len(token)
        else:
            pos += 1
    return None if quoted or pos > len(text) else count


class SeparatorCases(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 504)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), len(rows))
        languages = "java python javascript typescript tsx arkts go".split()
        buckets = product(languages, TOKENS, ("calibration", "heldout"), ("present", "absent", "unknown"))
        counts = Counter((r["language"], r["model"], r["split"], r["expected"]) for r in rows)
        self.assertEqual(counts, {bucket: 2 for bucket in buckets})

    def test_lexical_boundaries(self):
        self.assertEqual(visible("#####", "##"), 2)
        self.assertEqual(visible("^|||", "||"), 1)
        self.assertEqual(visible("'甲^'¶乙'^^¶", "¶"), 1)
        self.assertIsNone(visible("+,^", "+"))
        self.assertIsNone(visible(",'", ","))

    def test_rendered_rows(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                token = TOKENS[row["model"]]
                self.assertEqual(row["token"], token)
                source = row["source"]
                data = source.encode()
                self.assertEqual(source.count("draw("), 1)
                self.assertEqual(data[row["start"]:row["end"]], b"draw(x)")
                self.assertEqual(data[row["argStart"]:row["argEnd"]], b"x")
                self.assertEqual(row["argStart"], row["start"] + 5)
                self.assertEqual(row["argEnd"], row["end"] - 1)
                parts = re.split(r'\bif (?:day|\(day\))', source)
                self.assertEqual(len(parts), 2)
                held = row["split"] == "heldout"
                self.assertEqual(row["family"], "concat" if held else "local")
                if held:
                    self.assertRegex(parts[1], r'x :?= left \+ right;?\n    draw\(x\)')
                names = ["left", "right"] if held else ["x"]
                values = []
                for part in parts:
                    assignments = re.findall(r'\b(x|left|right) :?= "([^"]*)"', part)
                    self.assertEqual([key for key, _ in assignments], names)
                    values.append("".join(value for _, value in assignments))
                night, day = values
                self.assertEqual(visible(night, token), 0)
                count = visible(day, token)
                if count is None:
                    expected = ("protection", "unknown", None)
                elif count:
                    expected = ("regular", "present", [1])
                else:
                    expected = ("regular", "absent", [])
                self.assertEqual((row["group"], row["expected"], row["matching"]), expected)
