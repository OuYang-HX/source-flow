"""Check the hand-labelled Go exercises independently of source analysis."""

from collections import Counter
from unittest import TestCase

from evaluation.quality.go_caption_cases import cases


class GoCaptionCases(TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 24)
        for key in ("source", "id"):
            self.assertEqual(len({row[key] for row in rows}), 24)
        for split in ("calibration", "holdout"):
            labels = Counter((r["comparison"], r["agreement"]) for r in rows if r["split"] == split)
            self.assertEqual(labels, {
                ("literal-only", "uniform"): 4,
                ("literal-only", "divergent"): 1,
                ("parameter-component", "input"): 2,
                ("mixed", "input"): 1,
                (None, None): 4,
            })

    def test_argument(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertEqual(row["file"], "Studio.go")
                source, target = row["source"], row["target"]
                self.assertTrue(source.startswith("package studio\n"))
                self.assertIn("func draw(caption string) {}", source)
                self.assertEqual(source.count(f"draw({target})"), 1)
                code, arg = source.encode(), target.encode()
                start = code.rindex(arg)
                self.assertEqual(code[start-5:start+len(arg)+1], b"draw(" + arg + b")")
                if row["comparison"] is not None:
                    self.assertRegex(source, r'(?m)^import (?:[a-z]+ )?"strings"$')
                    self.assertIn(".WriteString(", source)
                    self.assertIn(".String()", source)
