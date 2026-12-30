import hashlib
import json
from collections import Counter
from pathlib import Path
import unittest

from evaluation.quality import azurite_cases as cases


class AzuriteTests(unittest.TestCase):
    def setUp(self):
        self.rows = cases.frozen()

    def test_identity(self):
        self.assertEqual(len(self.rows), 80)
        for key in ("id", "file", "source"):
            self.assertEqual(len({r[key] for r in self.rows}), 80)
        for r in self.rows:
            self.assertRegex(r["file"], r"^[A-Za-z0-9_]+\.sql$")
            self.assertEqual(r["language"], "sql")

    def test_fresh(self):
        other = cases.frozen()
        self.assertEqual(self.rows, other)
        self.rows[0].clear()
        self.assertTrue(other[0])

    def test_counts(self):
        counts = Counter((r["group"], r["split"]) for r in self.rows)
        self.assertEqual(counts, {
            ("regular", "calibration"): 48, ("regular", "holdout"): 16,
            ("protection", "calibration"): 12, ("protection", "holdout"): 4,
        })

    def test_label_contract(self):
        for r in self.rows:
            self.assertIs(r["guard"], r["group"] == "protection")
            if r["guard"]:
                self.assertIsNone(r["expected"])
            else:
                self.assertIn(type(r["expected"]), (int, type(None)))
            self.assertTrue(r["family"])

    def test_ranges(self):
        for r in self.rows:
            data = r["source"].encode()
            self.assertRegex(data, rb"^[ A-Za-z0-9_()+*/%,\-]+;? *\Z")
            self.assertNotIn(b"--", data)
            self.assertNotIn(b"/*", data)
            statement = data.strip().rstrip(b";").strip()
            self.assertEqual(statement[:7].upper(), b"SELECT ")
            expr = statement[6:].strip()
            self.assertTrue(expr)
            self.assertEqual(data[r["selectStart"]:r["selectEnd"]], statement)
            self.assertEqual(data[r["start"]:r["end"]], expr)
            self.assertEqual(r["selectEnd"], r["end"])
            self.assertTrue(0 <= r["selectStart"] < r["start"] < r["end"] <= len(data))

    def test_registration(self):
        path = Path(cases.__file__).parent / "results/azurite_cases/registration.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(record, cases.registration())
        inputs = {"id", "source", "file", "language"}
        for tag, fields in (("input", inputs), ("label", set(self.rows[0]) - inputs | {"id"})):
            payload = [{k: v for k, v in r.items() if k in fields} for r in self.rows]
            encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
            self.assertEqual(record[tag + "_sha256"], hashlib.sha256(encoded).hexdigest())
