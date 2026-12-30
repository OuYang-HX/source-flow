"""Checks for the synthetic paired review experiment."""
import io
import json
import unittest
from unittest.mock import patch

from evaluation.quality import edit_scale as scale


class EditScaleTests(unittest.TestCase):
    def test_edits_preserve_captions(self):
        for cell in scale.CELLS:
            size, count, width = cell
            before, after, records = scale.fixture(*cell)
            self.assertEqual(len(records), 40)
            self.assertEqual(sum(before[p] != after[p] for p in before), count)
            for record in records:
                p = record["file"]
                a, b = before[p], after[p]
                self.assertEqual(len(a), len(b))
                self.assertLess(size * 1024 - len(a), 40)
                span = record["range"]["byteOffset"]
                for data in (a, b):
                    self.assertEqual(data[span["start"]:span["end"]], b'"art"')
                if a != b:
                    self.assertEqual(b.count(b'"tan"'),
                                     1 if width == "local" else a.count(b'"red"'))

    def test_real_pair(self):
        stream = io.StringIO()
        scale.pair(scale.CELLS[0], 0, stream)
        row = json.loads(stream.getvalue())
        self.assertEqual(row["default"]["digest"], row["incremental"]["digest"])

    def test_offline_summary(self):
        rows = []
        for number in (-1, 0, 1):
            for i in range(len(scale.CELLS)):
                index = (i + max(0, number)) % len(scale.CELLS)
                arm = dict(wall=2, cpu=1, stats={}, digest="same", incrementalFiles=0)
                rows.append(dict(cell=scale.CELLS[index], round=number, snapshotBytes=10,
                                 first=scale.ARMS[(index + number) % 2],
                                 default=arm, incremental=dict(arm, wall=1)))
        rows.append(dict(rounds=2, cpu=48, pilot=24))
        result = scale.summarize(map(json.dumps, rows))
        self.assertTrue(all(r["ratio"] == 2 and r["wins"] == 2 for r in result))
        rows[12]["default"]["digest"] = "different"
        with self.assertRaises(ValueError):
            scale.summarize(map(json.dumps, rows))
        with self.assertRaises(ValueError):
            scale.summarize(map(json.dumps, rows[:-1]))

    def test_mismatch_is_retained(self):
        stream = io.StringIO()
        with patch.object(scale, "measure", side_effect=[({}, {}), ({"x": 1}, {})]):
            with self.assertRaisesRegex(ValueError, "different reports"):
                scale.pair(scale.CELLS[0], 0, stream)
        self.assertEqual(json.loads(stream.getvalue())["failure"], "ValueError")
