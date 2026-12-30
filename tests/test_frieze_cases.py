import hashlib
import json
import unittest
from collections import Counter, defaultdict

from evaluation.quality.frieze_cases import cases, registration


class FriezeCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        ids = [row["id"] for row in rows]
        self.assertEqual(ids, sorted(set(ids)))
        languages = "java python javascript typescript tsx arkts c cpp go rust sql"
        counts = Counter((r["language"], r["split"], r["expected"]) for r in rows)
        self.assertEqual(counts, {
            (language, split, label): 4
            for language in languages.split()
            for split in ("calibration", "heldout")
            for label in ("changed", "equal")
        })
        partitions = defaultdict(set)
        for row in rows:
            partitions[row["family"]].add(row["split"])
        self.assertTrue(all(len(splits) == 1 for splits in partitions.values()))

    def test_snapshots(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                self.assertEqual(set(row), {
                    "id", "language", "file", "family", "split", "expected", "before", "after"
                })
                a, b = row["before"], row["after"]
                self.assertNotEqual(a["source"], b["source"])
                self.assertEqual(row["expected"], "equal" if a["value"] == b["value"] else "changed")
                lines = []
                for snap in (a, b):
                    self.assertEqual(set(snap), {"source", "start", "end", "value"})
                    self.assertIs(type(snap["value"]), int)
                    data = snap["source"].encode()
                    start, end = snap["start"], snap["end"]
                    self.assertTrue(0 <= start < end <= len(data))
                    token = data[start:end].decode()
                    if row["language"] == "sql":
                        self.assertEqual(snap["source"], f"SELECT {token};\n")
                        self.assertRegex(token, r"^[0-9 +()\-]+$")
                    else:
                        self.assertRegex(token, r"^[a-z]+$")
                        self.assertTrue(data[:start].endswith(b"\n    return "))
                        self.assertIn(data[end:], (b"\n", b";\n}\n", b"\n}\n", b";\n} }\n"))
                        lines.append(data[data.rindex(b"\n", 0, start):])
                if lines:
                    self.assertEqual(lines[0], lines[1])

    def test_registration(self):
        rows = cases()
        inputs, labels = [], []
        for row in rows:
            labels.append(dict(id=row["id"], expected=row.pop("expected"),
                               before=row["before"].pop("value"), after=row["after"].pop("value")))
            inputs.append(row)
        expected = {}
        for key, data in (("cases", cases()), ("inputs", inputs), ("labels", labels)):
            raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            expected[key] = hashlib.sha256(raw.encode() + b"\n").hexdigest()
        self.assertEqual(registration(), expected)
