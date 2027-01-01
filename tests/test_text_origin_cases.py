"""Check the studio hand labels and selection contract without an analyzer."""

from collections import Counter
from unittest import TestCase

from evaluation.quality.text_origin_cases import cases


class TextOriginCases(TestCase):
    def test_population(self):
        rows = cases()
        self.assertEqual(len(rows), 140)
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        self.assertEqual(rows, cases())
        for split in ("calibration", "holdout"):
            for ext in ("py", "java", "js", "ts", "tsx", "ets", "go"):
                subset = [r for r in rows if r["split"] == split
                          and r["file"].endswith("." + ext)]
                self.assertEqual(len({r["source"] for r in subset}), 10)
                self.assertEqual(Counter((r["comparison"], r["agreement"]) for r in subset), {
                    ("literal-only", "uniform"): 4,
                    ("literal-only", "divergent"): 1,
                    ("parameter-component", "input"): 1,
                    ("mixed", "input"): 1,
                    (None, None): 3,
                })

    def test_selection(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                source, target = row["source"], row["target"]
                self.assertTrue(target)
                self.assertNotRegex(target, r"[;\s]")
                start = source.rindex(target)
                self.assertEqual(source.encode().rindex(target.encode()), len(source[:start].encode()))
                self.assertEqual(source[start-5:start], "draw(")
                self.assertIn(source[start+len(target):].splitlines()[0], (")", ");"))

    def test_distinct_exercises(self):
        seen = set()
        for row in cases():
            key = row["file"], "".join(row["source"].splitlines()[1:]).replace(" ", "")
            self.assertNotIn(key, seen)
            seen.add(key)
