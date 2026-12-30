import hashlib
import json
import unittest
from collections import defaultdict

from evaluation.quality.folio_cases import cases, registration


class FolioTests(unittest.TestCase):
    def test_structure(self):
        rows = cases()
        self.assertEqual(len(rows), 165)
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        splits = defaultdict(set)
        partitions = defaultdict(list)
        for r in rows:
            splits[r["model"], r["family"]].add(r["split"])
            partitions[r["model"], r["language"], r["split"]].append(r)
            data = r["source"].encode("utf-8")
            self.assertEqual(data[r["start"]:r["end"]], b"tone")
            self.assertEqual(data.rindex(b"return tone") + 7, r["start"])
            self.assertIn(r["inputs"], range(1, 5))
            if r["group"] == "protection":
                self.assertIsNone(r["outputs"])
                self.assertEqual(r["expected"], "unknown")
            else:
                self.assertEqual(r["group"], "regular")
                self.assertEqual(len(r["outputs"]), 1 << r["inputs"])
                values = set(r["outputs"]) - {None}
                self.assertTrue(values and all(isinstance(x, str) for x in values))
                self.assertEqual(r["expected"], "fixed" if len(values) == 1 else "varies")
        self.assertTrue(all(len(s) == 1 for s in splits.values()))
        self.assertEqual(len(partitions), 22)
        for model in ("record-text", "return-text"):
            for lang in ("python", "javascript", "typescript", "tsx", "arkts", "java"):
                if model == "record-text" and lang == "java":
                    continue
                for split, size in (("calibration", 7), ("heldout", 8)):
                    group = partitions[model, lang, split]
                    self.assertEqual(len(group), size)
                    self.assertEqual(len({r["family"] for r in group}), size)
                    regular = [r for r in group if r["group"] == "regular"]
                    self.assertEqual(len(regular), 6)
                    self.assertEqual({r["expected"] for r in regular}, {"fixed", "varies"})

    def test_registration(self):
        rows = cases()
        result = registration()
        self.assertEqual(result["count"], len(rows))
        self.assertEqual(sum(s["count"] for s in result["strata"]), len(rows))
        for s in result["strata"]:
            matches = sum(all(r[k] == v for k, v in s.items() if k != "count")
                          for r in rows)
            self.assertEqual(matches, s["count"])
        fields = set(rows[0])
        for name, keys in (("cases", fields),
                           ("inputs", fields - {"expected", "outputs"}),
                           ("labels", {"id", "expected", "outputs"})):
            payload = [{k: r[k] for k in keys} for r in rows]
            data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"),
                              sort_keys=True).encode("utf-8") + b"\n"
            self.assertEqual(result[name + "_sha256"], hashlib.sha256(data).hexdigest())
