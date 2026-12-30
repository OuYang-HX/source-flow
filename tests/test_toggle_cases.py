import re
import unittest
from collections import Counter, defaultdict

from evaluation.quality.toggle_cases import cases, registration


class ToggleCasesTest(unittest.TestCase):
    def test_distribution(self):
        items = cases()
        ids = [item["id"] for item in items]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual(len(items), 462)
        families = defaultdict(set)
        buckets = defaultdict(Counter)
        languages = "java javascript typescript tsx arkts python go rust c cpp sql".split()
        self.assertEqual(Counter(x["language"] for x in items), dict.fromkeys(languages, 42))
        for x in items:
            families[x["split"]].add(x["family"])
            buckets[x["language"], x["split"], x["family"]][x["expected"]] += 1
        self.assertEqual(set(families), {"calibration", "heldout"})
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))
        for split, names in families.items():
            self.assertEqual(len(names), 3)
            for language in languages:
                for name in names:
                    self.assertEqual(buckets[language, split, name], {
                        "always-true": 2, "always-false": 2, "mixed": 2, "unknown": 1,
                    })

    def test_targets_and_labels(self):
        for x in cases():
            with self.subTest(case=x["id"]):
                sql = x["language"] == "sql"
                raw = x["source"].encode("utf-8")
                start, end = x["start"], x["end"]
                self.assertTrue(0 < start < end < len(raw))
                self.assertTrue(raw[:start].endswith(b"SELECT " if sql else b"return "))
                suffix = raw[end:]
                if sql:
                    self.assertEqual(suffix, b" FROM drawing;\n")
                elif x["language"] in ("go", "python"):
                    self.assertTrue(suffix.startswith(b"\n"))
                else:
                    self.assertTrue(suffix.startswith(b";"))
                expr = raw[start:end].decode("utf-8")
                self.assertEqual((expr[0], expr[-1]), ("(", ")"))
                names = re.findall(r"\b(?:ink|dots|grid|halo)\b", expr)
                self.assertEqual(x["inputs"], list(dict.fromkeys(names)))
                self.assertTrue(1 <= len(x["inputs"]) <= 4)
                if not sql:
                    self.assertEqual(re.findall(r"\b(?:ink|dots|grid|halo)\b",
                                                raw[:start].decode()), x["inputs"])
                rows = x["rows"]
                if "stencil(" in expr:
                    self.assertEqual((x["group"], x["expected"], rows),
                                     ("protection", "unknown", None))
                    continue
                self.assertEqual(x["group"], "regular")
                self.assertIsInstance(rows, list)
                self.assertEqual(len(rows), 2 ** len(x["inputs"]))
                self.assertTrue(all(type(value) is bool for value in rows))
                expected = "mixed" if len(set(rows)) > 1 else (
                    "always-true" if rows[0] else "always-false"
                )
                self.assertEqual(x["expected"], expected)

    def test_fresh_data_and_registration(self):
        before = registration()
        self.assertEqual(before["count"], 462)
        for key in ("inputs_sha256", "labels_sha256"):
            self.assertRegex(before[key], r"^[0-9a-f]{64}$")
        item = next(x for x in cases() if x["rows"])
        item["inputs"].clear()
        item["rows"].clear()
        self.assertEqual(registration(), before)
