"""Independent checks of caption labels and terminal argument spans."""

from collections import Counter
from unittest import TestCase

from evaluation.quality.accumulator_cases import cases


class AccumulatorCases(TestCase):
    def test_labels(self):
        rows = cases()
        self.assertEqual(len(rows), 120)
        for key in ("source", "id"):
            self.assertEqual(len({row[key] for row in rows}), 120)
        for ext in ("java", "py", "js", "ts", "tsx", "ets"):
            for split in ("calibration", "holdout"):
                with self.subTest(extension=ext, split=split):
                    labels = Counter((r["comparison"], r["agreement"]) for r in rows
                                     if r["split"] == split and r["file"].endswith("." + ext))
                    self.assertEqual(labels, {
                        ("literal-only", "uniform"): 4,
                        ("literal-only", "divergent"): 1,
                        ("parameter-component", "input"): 1,
                        ("mixed", "input"): 1,
                        (None, None): 3,
                    })

    def test_terminal_read(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                source, target = row["source"], row["target"]
                ext = row["file"].rsplit(".", 1)[1]
                pattern = {
                    "java": r"^[a-z]+\.toString\(\)$",
                    "py": r'^""\.join\([a-z]+\)$',
                }.get(ext, r'^[a-z]+\.join\(""\)$')
                self.assertRegex(target, pattern)
                point = source.rindex(target)
                self.assertEqual(source[point-5:point], "draw(")
                self.assertEqual(source[point+len(target):].splitlines()[0],
                                 ")" if ext == "py" else ");")
                self.assertEqual(source.count(f"draw({target})"), 1)
