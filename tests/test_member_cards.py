"""Independent text and label checks for the classroom field selections."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.member_cards import cases


class MemberCardsTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 48)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 48)
        for model, split in product(("package", "open", "variable", "inner"),
                                    ("calibration", "heldout")):
            part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_selection(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertTrue(row["id"].startswith("member-"))
                self.assertEqual((row["file"], row["language"]), ("Scene.java", "java"))
                data = row["source"].encode("utf-8")
                start, end = row["start"], row["end"]
                self.assertNotIn(b"package ", data)
                self.assertNotIn(b"import ", data)
                line = data[data.rindex(b"\n", 0, start) + 1:data.index(b"\n", start)]
                self.assertEqual(data[start:end], line.strip())
                self.assertEqual(end, data.index(b";", start) + 1)
                self.assertIn(b"int ", data[start:end])

    def test_hand_labels(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                source = row["source"]
                field = source.encode()[row["start"]:row["end"]].decode()
                if row["group"] == "protection":
                    self.assertEqual((row["expected"], row["access"], row["final"], row["nested"]),
                                     ("unknown", None, None, None))
                    self.assertTrue("," in field or "@" in field or "<T>" in source
                                    or "extends Base" in source)
                    continue
                self.assertEqual(row["group"], "regular")
                words = field.split()
                access = words[0] if words[0] in ("public", "private", "protected") else "package"
                final = "final" in words
                nested = "top"
                if "class Panel" in source:
                    nested = "static" if "static class Panel" in source else "inner"
                self.assertEqual((row["access"], row["final"], row["nested"]), (access, final, nested))
                matches = {
                    "package": access == "package",
                    "open": access == "public",
                    "variable": access == "public" and not final,
                    "inner": nested == "inner",
                }
                self.assertEqual(row["expected"], "present" if matches[row["model"]] else "absent")
