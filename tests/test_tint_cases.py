import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path

from evaluation.quality import tint_cases


class TintTests(unittest.TestCase):
    def test_contract(self):
        rows = tint_cases.cases()
        self.assertEqual(rows, tint_cases.cases())
        for key in ("id", "source"):
            self.assertEqual(len({row[key] for row in rows}), 198)
        counts = Counter()
        for row in rows:
            self.assertEqual(set(row), set("id family source start end guard expected".split()))
            self.assertIs(type(row["guard"]), bool)
            self.assertEqual(row["guard"], row["family"] == "guard")
            sql = row["source"].encode("ascii")
            a, b = row["start"], row["end"]
            self.assertEqual(sql[:a], b"SELECT ")
            self.assertEqual(sql[b:], b";")
            self.assertGreater(b, a)
            self.assertEqual(sql.count(b";"), 1)
            self.assertEqual(sql.upper().count(b"SELECT"), 1)
            if row["guard"]:
                self.assertIsNone(row["expected"])
            else:
                counts[row["family"]] += 1
                if row["expected"] is not None:
                    self.assertIs(type(row["expected"]), int)
                    self.assertLessEqual(abs(row["expected"]), 4096)
        self.assertEqual(sorted(counts.values()), [14] * 13)

    def test_registration(self):
        def compact(x):
            return json.dumps(x, sort_keys=True, separators=(",", ":"),
                              ensure_ascii=False).encode("utf-8")

        def hash_bytes(raw):
            return hashlib.sha256(raw).hexdigest()

        src = Path(tint_cases.__file__)
        rows = tint_cases.cases()
        inputs, labels = [], []
        for row in rows:
            inputs.append({k: v for k, v in row.items()
                           if k not in ("guard", "family", "expected")})
            labels.append(dict(id=row["id"], guard=row["guard"],
                               expected=row["expected"], family=row["family"]))
        guards = sum(r["guard"] for r in rows)
        self.assertEqual(guards, 16)
        actual = dict(total=len(rows), ordinary=len(rows)-guards, guards=guards,
                      generator_sha256=hash_bytes(src.read_bytes()),
                      inputs_sha256=hash_bytes(compact(inputs)),
                      labels_sha256=hash_bytes(compact(labels)))
        registered = src.parent / "results/tint_cases/registration.json"
        self.assertEqual(registered.read_bytes(), compact(actual))
