"""Mechanical checks on the inert Java palette cards."""

from collections import Counter
from itertools import product
import unittest

from evaluation.quality.lazy_paints import cases


class LazyPaintsTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 24)
        for key in ("source", "id"):
            self.assertEqual(len({row[key] for row in rows}), 24)
        for model, split in product(("singleton", "double"), ("calibration", "heldout")):
            part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            self.assertEqual(len({r["family"] for r in part}), 6)
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})
            self.assertEqual(Counter(r["group"] for r in part), {"regular": 4, "protection": 2})

    def test_assignment(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertEqual((row["language"], row["file"]), ("java", "Scene.java"))
                data = row["source"].encode()
                start, end = row["start"], row["end"]
                self.assertIn(data[start:end], (b"brush = new Ink()", b"Scene.brush = new Ink()"))
                self.assertFalse(data[:start].splitlines()[-1].strip())
                self.assertEqual(data[end:end + 2], b";\n")
                self.assertFalse(data[end + 1:].strip(b" \n}"))
                self.assertEqual(data.count(b"{"), data.count(b"}"))
                self.assertEqual(data.count(b"void paint("), 1)

    def test_enclosing_scopes(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                if row["expected"] == "unknown":
                    self.assertEqual(row["group"], "protection")
                    self.assertIsNone(row["depth"])
                    self.assertIsNone(row["volatile"])
                    continue
                self.assertEqual(row["group"], "regular")
                # Each regular card consists of a single chain of enclosing blocks.
                source = row["source"]
                body = source.split("class Scene {", 1)[1].split("new Ink()", 1)[0]
                self.assertNotIn("}", body)
                self.assertIn("Ink brush;", body)
                self.assertEqual(row["depth"], body.count("synchronized"))
                self.assertIs(row["volatile"], "volatile" in body)
                tests = [i for i, line in enumerate(body.splitlines()) if "if (" in line]
                locks = [i for i, line in enumerate(body.splitlines())
                         if "static synchronized" in line or "synchronized (Scene.class)" in line]
                self.assertEqual(len(tests), 1 if row["model"] == "singleton" else 2)
                present = not any(i < tests[0] for i in locks)
                if row["model"] == "double":
                    self.assertTrue(any(i < tests[1] for i in locks))
                    present = present and not row["volatile"]
                self.assertEqual(row["expected"], "present" if present else "absent")
