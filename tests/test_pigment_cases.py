import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / "evaluation/quality"
sys.path.insert(0, str(ROOT))
import pigment_cases as gen
sys.path.pop(0)


class Pigment(unittest.TestCase):
    def setUp(self):
        self.cases = gen.frozen()

    def test_identity(self):
        self.assertEqual(len(self.cases), 112)
        for key in ("id", "file", "source"):
            self.assertEqual(len({c[key] for c in self.cases}), 112)
        for c in self.cases:
            self.assertEqual(set(c), set("id language file source start end family group truth".split()))
            self.assertTrue(c["id"] and c["family"])
            self.assertEqual(c["language"], "java")

    def test_bytes(self):
        for c in self.cases:
            raw = c["source"].encode()
            self.assertEqual(raw.count(b"assert "), 1)
            start = raw.index(b"assert ")
            self.assertEqual((start, raw.index(b";", start)+1), (c["start"], c["end"]))

    def test_rows(self):
        for c in self.cases:
            t = c["truth"]
            if c["group"] == "protection":
                self.assertIsNone(t)
                continue
            count = c["source"].split("void paint(")[1].split(")")[0].count("boolean")
            self.assertIn(count, range(4))
            self.assertEqual(set(t), {"enabled", "disabled"})
            for rows in t.values():
                self.assertEqual(len(rows), 1 << count)
            for on, off in zip(t["enabled"], t["disabled"]):
                self.assertIn(on, [["passed",1,False], ["stopped",1,True], ["bypassed",0,False]])
                self.assertEqual(off, ["skipped",1,False] if on[1] else on)

    def test_bit_order(self):
        for i, row in enumerate(gen._regular(0, 3)["truth"]["enabled"]):
            self.assertEqual(row[2], i in (1, 5))

    def test_registration(self):
        path = ROOT / "results/pigment_cases/registration.json"
        record = gen.registration()
        self.assertEqual(record["counts"], {"regular":96, "protection":16})
        self.assertEqual(record["total"], len(self.cases))
        self.assertEqual(path.read_bytes(), json.dumps(record, sort_keys=True, separators=(",", ":")).encode())
        self.assertEqual(record["generator_sha256"], hashlib.sha256((ROOT / "pigment_cases.py").read_bytes()).hexdigest())
        for key, data in [
            ("truth", [{"truth":c["truth"], "id":c["id"]} for c in self.cases]),
            ("inputs", [{k:c[k] for k in c if k != "truth"} for c in self.cases])
        ]:
            blob = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
            self.assertEqual(record[key + "_sha256"], hashlib.sha256(blob).hexdigest())


if __name__ == "__main__":
    unittest.main()
