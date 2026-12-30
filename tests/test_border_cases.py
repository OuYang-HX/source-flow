"""Check the static corpus as data, without loading any drawing snippets."""

import hashlib
import json
import unittest
from collections import Counter, defaultdict

from evaluation.quality.border_cases import cases, registration


class BorderCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        ids = [row["id"] for row in rows]
        self.assertEqual(ids, sorted(set(ids)))
        counts = Counter()
        partitions = defaultdict(set)
        for row in rows:
            self.assertEqual(set(row), set(
                "id language file source start end expected leaves family split group".split()
            ))
            counts[row["language"], row["split"], row["group"], row["expected"]] += 1
            partitions[row["family"]].add(row["split"])
            if row["language"] == "arkts":
                self.assertTrue(row["file"].endswith(".ets"))
        self.assertTrue(all(len(splits) == 1 for splits in partitions.values()))
        wanted = Counter()
        for lang in "java javascript typescript tsx arkts python go rust c cpp".split():
            for split in ("calibration", "heldout"):
                for label in ("literal-only", "parameter-component", "mixed"):
                    wanted[lang, split, "regular", label] = 3
                wanted[lang, split, "protection", "unknown"] = 3
        self.assertEqual(counts, wanted)

    def test_byte_ranges(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                data = row["source"].encode("utf-8")
                self.assertNotIn(b"@", data)
                self.assertEqual(data.count(b"mark("), 1)
                start, end = row["start"], row["end"]
                self.assertEqual(data[start-5:start], b"mark(")
                self.assertIn(b"+", data[start:end])
                self.assertEqual(data[end:data.index(b"\n", end)], b")"
                                 if row["language"] in ("go", "python") else b");")
                spans = row["leaves"]
                if row["group"] == "protection":
                    self.assertIsNone(spans)
                    continue
                self.assertTrue(spans)
                self.assertEqual(spans, [list(pair) for pair in sorted(set(map(tuple, spans)))])
                tokens = []
                for lo, hi in spans:
                    self.assertTrue(0 <= lo < hi <= len(data))
                    token = data[lo:hi].decode("utf-8")
                    self.assertRegex(token, r"^(?:[0-9]+|x|y)$")
                    if token in ("x", "y"):
                        self.assertLess(lo, data.index(b"\n", data.index(b"draw(")))
                        self.assertGreater(lo, data.index(b"draw("))
                    tokens.append(token)
                self.assertEqual(all(t.isdigit() for t in tokens), row["expected"] == "literal-only")

    def test_registration(self):
        rows = cases()
        labels = []
        for row in rows:
            labels.append(dict(id=row["id"], expected=row["expected"], leaves=row["leaves"]))
        inputs = [dict(row) for row in rows]
        for row in inputs:
            del row["expected"], row["leaves"]
        expected = {}
        for key, data in (("cases", rows), ("inputs", inputs), ("labels", labels)):
            payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            expected[key] = hashlib.sha256(payload.encode("utf-8") + b"\n").hexdigest()
        self.assertEqual(registration(), expected)
