import json
from pathlib import Path
import runpy
import unittest
from collections import Counter

ROOT = Path(__file__).resolve().parents[1] / "evaluation/quality"
M = runpy.run_path(str(ROOT / "mica_cases.py"))
CASES = M["frozen"]()


class Worksheet(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(set(c["id"] for c in CASES)), 112)
        for split, half in (("calibration", 32), ("holdout", 16)):
            counts = Counter(c["expected"] for c in CASES if c["split"] == split)
            self.assertEqual(counts, dict(over=half, within=half, unknown=8))

    def test_offsets(self):
        for c in CASES:
            raw = c["source"].encode()
            self.assertEqual((c["start"], c["end"]), (raw.index(b"WHERE "), len(raw)-1))
            self.assertTrue(raw.endswith(b";"))
            self.assertEqual(raw.count(b";"), 1)

    def test_domains(self):
        for c in CASES:
            d = c["contract"]
            rate = d["rowsPerKey"]
            self.assertTrue(10000 <= rate <= 200000)
            self.assertGreaterEqual(rate * (d["maxKey"] - d["minKey"] + 1), 1000000)
            if c["group"] == "protection":
                self.assertEqual([c[k] for k in M["LABELS"]], ["unknown", None, None, None])
                continue
            seen = set()
            for name in ("ranges", "unknownRanges"):
                prev = d["minKey"] - 2
                for a, b in c[name]:
                    self.assertTrue(prev + 1 < a <= b <= d["maxKey"])
                    self.assertTrue(seen.isdisjoint(range(a, b+1)))
                    seen.update(range(a, b+1))
                    prev = b
                if name == "ranges":
                    self.assertEqual(c["rows"], len(seen) * rate)
            self.assertEqual(c["expected"] == "over", c["rows"] > d["maximumRows"])

    def test_logic(self):
        values = [False, None, True]
        for i, a in enumerate(values):
            self.assertIs(M["negate"](a), values[2-i])
            for j, b in enumerate(values):
                self.assertIs(M["combine"]("AND", a, b), values[min(i,j)])
                self.assertIs(M["combine"]("OR", a, b), values[max(i,j)])
        for op in M["OPS"]:
            self.assertIsNone(M["compare"](op, None, 2))
            self.assertIsNone(M["compare"](op, -1, None))

    def test_registration(self):
        path = ROOT / "results/mica_cases/registration.json"
        self.assertEqual(json.loads(path.read_text()), M["registration"]())
        self.assertEqual(CASES, M["frozen"]())


if __name__ == "__main__":
    unittest.main()
