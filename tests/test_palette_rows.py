from collections import Counter
import hashlib
import json
from pathlib import Path
import unittest

from evaluation.quality import palette_rows


class PaletteTests(unittest.TestCase):
    def test_shape(self):
        rows = palette_rows.frozen()
        self.assertEqual(len(rows), 44)
        for field in ("file", "id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 44)
        for row in rows:
            self.assertEqual(row["language"], "sql")
            text = row["source"]
            self.assertTrue(text.upper().startswith("SELECT "))
            self.assertEqual(text.upper().count("SELECT"), 1)
            self.assertEqual(text.count(";"), 1)
            self.assertTrue(text.endswith(";"))
            self.assertFalse(text[-2].isspace())
            self.assertEqual((row["start"], row["end"]), (0, len(text.encode()) - 1))

    def test_values(self):
        differences = Counter()
        widths = Counter()
        for row in palette_rows.frozen():
            if row["group"] == "protection":
                self.assertIsNone(row["truth"])
                continue
            self.assertEqual(row["group"], "regular")
            values = row["truth"]
            self.assertTrue(all(type(v) is int and 0 <= v <= 30 for v in values))
            widths[len(values)] += 1
            differences[values[0] - len(values) + 1] += 1
            compact = row["source"].upper().replace(" ", "").replace("\n", "")
            self.assertEqual(compact, "SELECT" + ",".join(map(str, values)) + ";")
        self.assertEqual(widths, dict.fromkeys(range(1, 13), 3))
        self.assertEqual(differences, {0: 12, -1: 11, 1: 12, 30: 1})

    def test_independence(self):
        rows = palette_rows.frozen()
        rows[0]["truth"].append(29)
        self.assertEqual(palette_rows.frozen()[0]["truth"], [0])

    def test_registration(self):
        module = Path(palette_rows.__file__)
        path = module.parent / "results/palette_rows/registration.json"
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved, palette_rows.registration())
        self.assertEqual(saved["generator_sha256"], hashlib.sha256(module.read_bytes()).hexdigest())
