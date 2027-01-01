"""Recount the handwritten rows from the printed assignments without executing them."""
from collections import Counter
from itertools import product
import re
import unittest

from evaluation.quality.sigil_cases import cases


def count_marks(text, position):
    if position == "interior":
        return text.strip("~").count("~")
    edge = text if position == "leading" else text[::-1]
    return len(edge) - len(edge.lstrip("~"))


class SigilCases(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 504)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), len(rows))
        languages = "java python javascript typescript tsx arkts go".split()
        models = [f"{p}-{n}" for p in ("leading", "trailing", "interior") for n in (1, 2)]
        buckets = product(languages, models, ("calibration", "heldout"), ("present", "absent", "unknown"))
        self.assertEqual(Counter((r["language"], r["model"], r["split"], r["expected"]) for r in rows),
                         {bucket: 2 for bucket in buckets})

    def test_rendered_rows(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                source = row["source"]
                data = source.encode()
                call = data[row["start"]:row["end"]].decode()
                arg = data[row["argStart"]:row["argEnd"]].decode()
                self.assertEqual(call, f"draw({arg})")
                self.assertEqual(source.count("draw("), 1)
                self.assertEqual(row["argStart"], row["start"] + 5)
                self.assertEqual(row["argEnd"], row["end"] - 1)
                if arg.startswith("remote("):
                    self.assertEqual((row["group"], row["expected"], row["matching"]),
                                     ("protection", "unknown", None))
                    continue
                self.assertEqual(row["group"], "regular")
                self.assertIn(arg, ("x", "left + right", "join(left, right)"))
                if arg.startswith("join("):
                    self.assertIn("return a + b", source)
                position, threshold = row["model"].split("-")
                parts = re.split(r'\bif (?:day|\(day\))', source)
                self.assertEqual(len(parts), 2)
                matching = []
                for i, part in enumerate(parts):
                    values = dict(re.findall(r'(x|left|right) :?= "([^"]*)"', part))
                    value = values["x"] if arg == "x" else values["left"] + values["right"]
                    if count_marks(value, position) >= int(threshold):
                        matching.append(i)
                self.assertEqual(row["matching"], matching)
                self.assertEqual(row["expected"], "present" if matching else "absent")
