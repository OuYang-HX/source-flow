"""Static inventory and complete argument checks for the caption snapshots."""

from collections import Counter
from unittest import TestCase

from evaluation.quality.snapshot_text_cases import cases


class SnapshotTextCases(TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 120)
        for key in ("source", "id"):
            self.assertEqual(len({row[key] for row in rows}), 120)
        for ext in ("py", "java", "js", "ts", "tsx", "ets"):
            for split in ("calibration", "holdout"):
                with self.subTest(ext=ext, split=split):
                    labels = Counter((r["comparison"], r["agreement"]) for r in rows
                                     if r["file"].endswith("." + ext) and r["split"] == split)
                    self.assertEqual(labels, {
                        ("literal-only", "uniform"): 4,
                        ("literal-only", "divergent"): 1,
                        ("parameter-component", "input"): 1,
                        ("mixed", "input"): 1,
                        (None, None): 3,
                    })

    def test_saved_values_and_final_read(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                source, target = row["source"], row["target"]
                self.assertNotRegex(source, r"captionSlot|[@!]")
                self.assertEqual(target.strip(), target)
                self.assertNotIn(";", target)
                data, arg = source.encode(), target.encode()
                start = data.rindex(arg)
                self.assertEqual(data[start-5:start+len(arg)+1], b"draw(" + arg + b")")
                self.assertEqual(source.count(f"draw({target})"), 1)
                if row["comparison"] is not None:
                    self.assertRegex(source, r' = (?:[a-z]+\.toString\(\)|""\.join\([a-z]+\)|[a-z]+\.join\(""\));?\n')
