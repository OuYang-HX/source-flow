import hashlib
import json
import unittest
from collections import Counter, defaultdict

from evaluation.quality.vine_cases import cases, registration


class VineCasesTest(unittest.TestCase):
    def test_coverage(self):
        rows = cases()
        ids = [r["id"] for r in rows]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual(len(rows), 220)
        strata = defaultdict(Counter)
        families = defaultdict(set)
        for row in rows:
            strata[row["language"], row["split"]][row["group"], row["expected"]] += 1
            families[row["split"]].add(row["family"])
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))
        for lang in "java python javascript typescript tsx arkts c cpp go rust".split():
            for split in ("calibration", "heldout"):
                self.assertEqual(strata[lang, split], {
                    ("regular", "literal-only"): 3,
                    ("regular", "parameter-component"): 3,
                    ("regular", "mixed"): 3,
                    ("protection", "unknown"): 2,
                })

    def test_spans(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                data = row["source"].encode("utf-8")
                self.assertNotRegex(data, rb"[@^]")
                a, b = row["start"], row["end"]
                self.assertEqual(data[a - 7:a], b"return ")
                self.assertRegex(data[a:b], rb"^[a-zA-Z]+$")
                self.assertIn(data[b:b + 1], (b";", b"\n"))
                leaves = row["leaves"]
                if row["group"] == "protection":
                    self.assertIsNone(leaves)
                    continue
                self.assertTrue(leaves)
                previous = 0
                tokens = []
                for start, end in leaves:
                    self.assertTrue(previous <= start < end <= len(data))
                    previous = end
                    tokens.append(data[start:end])
                    self.assertRegex(tokens[-1], rb"^(?:[a-zA-Z]+|[1-9][0-9]*)$")
                self.assertEqual(any(t.isalpha() for t in tokens),
                                 row["expected"] != "literal-only")

    def test_position_identity_and_unused_arguments(self):
        rows = [r for r in cases() if r["group"] == "regular"]
        observed = set()
        for row in rows:
            data = row["source"].encode()
            tokens = [data[a:b] for a, b in row["leaves"]]
            if b"takeAxis(" in data or b"columnSize(" in data:
                self.assertTrue({b"7", b"9"}.isdisjoint(tokens))
                observed.add("unused")
            if tokens.count(b"4") >= 2:
                observed.add("repeated")
        self.assertEqual(observed, {"unused", "repeated"})

    def test_registration(self):
        rows = cases()
        fields = {"expected", "leaves"}
        inputs = [{k: v for k, v in r.items() if k not in fields} for r in rows]
        labels = [{k: r[k] for k in fields | {"id"}} for r in rows]

        def digest(data):
            encoded = json.dumps(data, ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":")).encode("utf-8")
            return hashlib.sha256(encoded + b"\n").hexdigest()

        self.assertEqual(registration(), dict(cases=digest(rows), inputs=digest(inputs),
                                              labels=digest(labels)))
