"""Inventory and source recipe checks, independent of any encounter analysis."""

from collections import Counter
from unittest import TestCase

from evaluation.quality.encounter_cards import cases


class EncounterCardsTest(TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 26)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), 26)
        for split in ("calibration", "heldout"):
            group = [r for r in rows if r["split"] == split]
            self.assertEqual(Counter(r["expected"] for r in group),
                             {"must": 3+int(split=="calibration"), "distinct": 3+int(split=="heldout"),
                              "may": 2, "unknown": 4})
            regular = [r["source"] for r in group if r["expected"] != "unknown"]
            self.assertEqual({s.split(";")[0].split(".")[-1] for s in regular},
                             {"ArrayList", "LinkedList", "LinkedHashSet", "HashSet"})
            self.assertEqual({("break;" in r["source"]) for r in group if r["expected"] == "may"},
                             {False, True})

    def test_recipe(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertEqual(set(row), {"id", "split", "source", "expected"})
                source = row["source"]
                kind = source.split(";")[0].split(".")[-1]
                self.assertIn(kind, {"ArrayList", "LinkedList", "LinkedHashSet", "HashSet"})
                self.assertTrue(source.startswith(f"import java.util.{kind};\nclass Ink "))
                self.assertIn("class Pad {\n    static void draw() {", source)
                self.assertIn(f"{kind}<Ink> set = new {kind}<Ink>();", source)
                self.assertEqual(source.count("new Ink()"), 3)
                self.assertEqual(source.count("for ("), 1)
                before, loop = source.split("for (Ink item : ")
                self.assertIn("Ink left = ", before)
                self.assertIn("Ink right = ", before)
                self.assertIn("set.add(", before)
                self.assertIn("left = item;", loop)
                self.assertEqual(source.count("boolean mark = true;"), 1)
                self.assertTrue(source.endswith("        boolean mark = true;\n    }\n}\n"))
                if row["expected"] == "may":
                    self.assertEqual(kind, "HashSet")
                if row["expected"] != "unknown":
                    self.assertIn("class Ink {}", source)
                    self.assertNotIn(".add(", loop)
