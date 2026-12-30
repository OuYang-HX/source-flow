import re
import unittest
from collections import Counter

from evaluation.quality.stencil_cases import cases, registration


class StencilCasesTest(unittest.TestCase):
    def test_partition(self):
        rows = cases()
        ids = [r["id"] for r in rows]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual(len(set(r["source"] for r in rows)), 36)
        self.assertEqual(len(rows), 36)
        self.assertEqual({r["split"] for r in rows}, {"calibration", "heldout"})
        self.assertEqual(len({r["family"] for r in rows}), 6)
        for split in ("calibration", "heldout"):
            subset = [r for r in rows if r["split"] == split]
            families = {r["family"] for r in subset}
            self.assertEqual(len(families), 3)
            for family in families:
                self.assertEqual(
                    Counter(r["expected"] for r in subset if r["family"] == family),
                    {"literal-only": 2, "parameter-component": 2, "unknown": 2},
                )

    def test_locations(self):
        for r in cases():
            with self.subTest(case=r["id"]):
                self.assertEqual((r["language"], r["file"]), ("cpp", "Plot.cpp"))
                data = r["source"].encode("utf-8")
                self.assertNotRegex(data, rb"[\[\]]")
                calls = list(re.finditer(rb"\bmark\(([^,;]+)\);", data))
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0].span(1), (r["start"], r["end"]))
                if r["expected"] == "unknown":
                    self.assertEqual(r["group"], "protection")
                    self.assertIsNone(r["leaves"])
                    continue
                self.assertEqual(r["group"], "regular")
                params = {m.span(1) for m in re.finditer(rb"int ([xy])\b", data)}
                numbers = {m.span() for m in re.finditer(rb"\b\d+\b", data)}
                spans = list(map(tuple, r["leaves"]))
                self.assertTrue(spans)
                self.assertEqual(spans, sorted(set(spans)))
                self.assertEqual(set(spans) - params, numbers)
                self.assertEqual(bool(set(spans) & params), r["expected"] == "parameter-component")

    def test_freshness_and_digests(self):
        rows = cases()
        snapshot = registration()
        self.assertEqual(snapshot["count"], 36)
        for field in ("inputs_sha256", "labels_sha256"):
            self.assertRegex(snapshot[field], r"^[0-9a-f]{64}$")
        first = next(r for r in rows if r["leaves"])
        first["leaves"][0][0] = -1
        first["source"] = ""
        self.assertNotEqual(rows, cases())
        self.assertEqual(snapshot, registration())
