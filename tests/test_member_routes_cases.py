"""Check the independent classroom labels and byte selections."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.member_routes_cases import cases


_HOPS = {
    "direct-read": 1, "direct-write": 1, "private-read": 0, "shadow-read": 0,
    "outside-read": None, "recursive-read": None,
    "indirect-read": 2, "layered-write": 3, "separate-edge": 0, "layered-shadow": 0,
    "outside-layer": None, "recursive-layer": None,
}


class MemberRoutesCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 36)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), 36)
        for model, split in product(("copy", "persist", "publicUse"), ("calibration", "heldout")):
            part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            self.assertEqual(len({r["family"] for r in part}), 6)
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_field_selection(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertTrue(row["id"].startswith("route-"))
                self.assertEqual((row["language"], row["file"]), ("java", "Scene.java"))
                source = row["source"]
                self.assertNotRegex(source, r"(?m)^\s*(package|import)\b")
                data = source.encode()
                start, end = row["start"], row["end"]
                field = data[start:end].decode()
                self.assertEqual(field, source.splitlines()[2].strip())
                self.assertRegex(field, r"^(?:(?:public|private|protected|static|final|transient) )*"
                                        r"int [a-z]+(?: = [0-9]+)?;$")
                self.assertEqual(data[end:end + 1], b"\n")
                self.assertEqual("hops" in row, row["model"] == "publicUse")
                if row["model"] == "publicUse":
                    self.assertEqual(row["hops"], _HOPS[row["family"]])
                if row["expected"] == "unknown":
                    self.assertEqual(row["group"], "protection")
                    for key in ("access", "final", "nested"):
                        self.assertIsNone(row[key])
                    continue
                self.assertEqual((row["group"], row["nested"]), ("regular", "top"))
                modifiers = field.split("int ")[0].split()
                access = next((m for m in modifiers if m in ("public", "private", "protected")),
                              "package")
                self.assertEqual(row["access"], access)
                self.assertIs(row["final"], "final" in modifiers)
                if row["model"] == "publicUse":
                    self.assertEqual(field, "private int shade;")
                    self.assertEqual(source.splitlines()[1], "public class Scene {")
                    present = row["hops"] > 0
                else:
                    self.assertNotIn("(", source)
                    marker = ("java.lang.Cloneable" if row["model"] == "copy"
                              else "java.io.Serializable")
                    present = "implements " + marker in source and "static" not in modifiers
                    if row["model"] == "persist" and "transient" in modifiers:
                        present = False
                self.assertEqual(row["expected"], "present" if present else "absent")
