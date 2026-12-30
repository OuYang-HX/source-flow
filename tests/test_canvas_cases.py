import hashlib
import json
import unittest
from collections import Counter, defaultdict
from itertools import product

from evaluation.quality.canvas_cases import cases, registration


class CanvasCasesTest(unittest.TestCase):
    def test_inventory(self):
        data = cases()
        ids = [c["id"] for c in data]
        self.assertEqual(ids, sorted(set(ids)))
        families = defaultdict(list)
        counts = Counter()
        for c in data:
            self.assertEqual(set(c), set(
                "id language file source model inputs entry components rows expected family split group".split()
            ))
            families[c["family"]].append(c)
            counts[c["language"], c["model"], c["split"], c["group"], c["expected"]] += 1
        self.assertEqual(len(families), 56)
        for pair in families.values():
            self.assertCountEqual([c["language"] for c in pair], ["java", "python"])
            for key in ("model", "split", "group", "inputs", "rows", "expected"):
                self.assertEqual(pair[0][key], pair[1][key])
        self.assertEqual(len(data), 112)
        for bucket in product(("python", "java"), ("platform", "runtime"), ("calibration", "heldout")):
            for label in ("all", "some", "none"):
                self.assertEqual(counts[bucket + ("regular", label)], 4)
            self.assertEqual(counts[bucket + ("protection", "unknown")], 2)

    def test_spans_and_coverage(self):
        for c in cases():
            src = c["source"].encode()
            java = c["language"] == "java"
            prefix = "static void " if java else "def "
            self.assertIn(c["inputs"], range(2, 5))
            self.assertIn(len(c["components"]), range(2, 5))
            previous = 0
            for index, (start, end) in enumerate([c["entry"], *c["components"]]):
                self.assertTrue(previous <= start < end < len(src))
                self.assertEqual(src[end:end + 1], b"\n")
                decl = src[start:end].decode()
                self.assertTrue(decl.startswith(prefix))
                self.assertTrue(decl.endswith("}" if java else "return" if index else ")"))
                previous = end
            self.assertEqual(prefix + "brush(" in c["source"], c["split"] == "heldout")
            if c["group"] == "protection":
                self.assertIsNone(c["rows"])
                self.assertGreater(c["source"].count("paint("), 1)
                continue
            self.assertEqual(len(c["components"]), len(c["rows"]))
            universe = set(range(1 << c["inputs"]))
            for rows in c["rows"]:
                self.assertEqual(rows, sorted(set(rows)))
                self.assertTrue(set(rows) <= universe)
            union = set().union(*c["rows"])
            self.assertEqual(c["expected"], "all" if union == universe else "some" if union else "none")

    def test_registration(self):
        data = cases()
        inputs, labels = [], []
        for row in data:
            item = row.copy()
            labels.append(dict(id=item["id"], expected=item.pop("expected"), rows=item.pop("rows")))
            inputs.append(item)
        actual = registration()
        self.assertEqual(set(actual), {"cases", "inputs", "labels"})
        for key, records in dict(cases=data, inputs=inputs, labels=labels).items():
            raw = json.dumps(records, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
            self.assertEqual(actual[key], hashlib.sha256((raw + "\n").encode()).hexdigest())
