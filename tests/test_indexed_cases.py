import re
import unittest
from collections import Counter

from evaluation.quality.indexed_cases import cases


class IndexedCasesTest(unittest.TestCase):
    def test_denominators(self):
        counts = Counter((c["family"], c["split"], c["expected"]) for c in cases())
        self.assertEqual(counts, {
            (family, split, label): 2
            for family in ("array", "array-list", "linked-list", "map")
            for split in ("calibration", "heldout")
            for label in ("must", "may", "distinct", "unknown")
        })

    def test_independent_sources_and_records(self):
        items = cases()
        self.assertEqual(len({c["id"] for c in items}), 64)
        sources = [" ".join(c["files"]["Canvas.java"].split()) for c in items]
        self.assertEqual(len(set(sources)), 64)
        items[0]["files"].clear()
        items[0]["equalRows"].clear()
        fresh = cases()
        self.assertEqual(fresh[1:], items[1:])
        self.assertEqual(fresh[0]["equalRows"], [0, 1])
        self.assertIn("Canvas.java", fresh[0]["files"])

    def test_selection_and_hand_labels(self):
        labels = {(0, 1): "must", (0,): "may", (1,): "may", (): "distinct"}
        for item in cases():
            with self.subTest(case=item["id"]):
                self.assertEqual(item["file"], "Canvas.java")
                self.assertEqual(set(item["files"]), {"Ink.java", "Canvas.java"})
                self.assertEqual(item["files"]["Ink.java"].strip(), "class Ink {}")
                source = item["files"][item["file"]].encode("utf-8")
                start, end = item["start"], item["end"]
                self.assertEqual(source[start:end], b"inspect()")
                self.assertEqual(start, source.rindex(b"inspect()"))
                self.assertEqual(source[end:].split(), [b";", b"}", b"}"])
                for name in ("left", "right"):
                    self.assertEqual(len(re.findall(rf"\bInk {name} =", source[:start].decode())), 1)
                rows = item["equalRows"]
                unresolved = re.search(rb"\b(blend|shade|slot|index|mix|tint|choose|key)\(", source)
                if rows is None:
                    self.assertEqual(item["expected"], "unknown")
                    self.assertIsNotNone(unresolved)
                else:
                    self.assertIsNone(unresolved)
                    self.assertIsInstance(rows, list)
                    self.assertTrue(all(type(row) is int for row in rows))
                    self.assertEqual(labels[tuple(rows)], item["expected"])
