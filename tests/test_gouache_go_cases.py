import hashlib
import json
from pathlib import Path
import re
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1] / "evaluation/quality"
MOD = runpy.run_path(str(ROOT / "gouache_go_cases.py"))


class Gouache(unittest.TestCase):
    def test_freeze(self):
        cases = MOD["frozen"]()
        self.assertEqual(len(cases), 40)
        for key in ("id", "file", "source"):
            self.assertEqual(len({c[key] for c in cases}), 40)
        def encode(x):
            return (json.dumps(x, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
        labels = [{"id": c["id"], "rows": c.pop("rows")} for c in cases]
        reg = MOD["registration"]()
        for key, data in (("input", cases), ("labels", labels)):
            self.assertEqual(reg[key + "_sha256"], hashlib.sha256(encode(data)).hexdigest())
        self.assertEqual((ROOT / "results/gouache_go_cases/registration.json").read_bytes(), encode(reg))

    def test_ranges(self):
        for c in MOD["frozen"]():
            src = c["source"].encode()
            block = src[c["start"]:c["end"]]
            self.assertTrue(block.startswith(b"if ") and block.endswith(b"}"))
            self.assertEqual(block.count(b"{"), block.count(b"}"))
            self.assertEqual(block.count(b"if "), 1)
            events = c["contract"]["events"]
            body = src.index(b"func paint")
            self.assertEqual([m.span() for m in re.compile(rb"(?:wash|dab|flip|layer)\(\)").finditer(src, body)],
                             [(e["start"], e["end"]) for e in events])
            n = len(events[0]["next"])
            self.assertIn(n, (2, 3))
            for e in events:
                self.assertEqual(len(e["next"]), n)
                self.assertTrue(set(e["next"]) <= set(range(n)))

    def test_rows(self):
        counts = [0, 0]
        for c in MOD["frozen"]():
            if c["group"] == "protection":
                self.assertIsNone(c["rows"])
                continue
            self.assertEqual(len(c["rows"]), 4)
            rows = list(filter(None, c["rows"]))
            self.assertTrue(rows)
            for row in rows:
                self.assertIs(type(row["condition"]), bool)
                self.assertIs(type(row["state"]), int)
            counts[all((r["state"] in c["contract"]["allowed"]) == r["condition"] for r in rows)] += 1
        self.assertEqual(counts, [16, 16])


if __name__ == "__main__":
    unittest.main()
