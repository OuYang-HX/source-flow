import json
import re
import runpy
import unittest
from pathlib import Path

QUALITY = Path(__file__).resolve().parents[1] / "evaluation/quality"
GEN = runpy.run_path(str(QUALITY / "chalk_cases.py"))


class ChalkTest(unittest.TestCase):
    def test_registration(self):
        data = (QUALITY / "results/chalk_cases/registration.json").read_bytes()
        self.assertEqual(json.loads(data), GEN["registration"]())
        self.assertFalse(data.endswith(b"\n"))

    def test_units(self):
        cases = GEN["frozen"]()
        self.assertEqual(len(cases), 104)
        self.assertEqual(len({c["id"] for c in cases}), 104)
        self.assertEqual(sum(c["group"] == "regular" for c in cases), 96)
        outcomes = set()
        for c in cases:
            self.assertIn(len(c["providers"]), (1, 2))
            for item in [c] + c["providers"]:
                span = item["source"].encode()[item["start"]:item["end"]].decode()
                if item is c:
                    self.assertEqual(span, re.findall("assert [^;]+;", c["source"])[0])
                else:
                    self.assertEqual(span, Path(item["file"]).stem)
                    self.assertIn("public final class " + span + " {", item["source"])
            if c["group"] == "protection":
                self.assertIsNone(c["truth"])
                continue
            size = 2 ** re.search(r"draw\((.*?)\)", c["source"])[1].count("boolean")
            on, off = (c["truth"][m] for m in ("enabled", "disabled"))
            self.assertEqual(len(on), size)
            self.assertEqual(len(off), size)
            outcomes.add(any(row[2] for row in on))
            for a, b in zip(on, off):
                if not a[1]:
                    self.assertIn(a[0], ("returned", "bypassed"))
                    self.assertEqual(a, b)
                else:
                    self.assertEqual(a[0], "stopped" if a[2] and a[1] == 1 else "passed")
                    self.assertEqual(b[0], "skipped")
                    self.assertLessEqual(a[1], b[1])
                self.assertFalse(b[2])
        self.assertEqual(outcomes, {True, False})

    def test_late_failure(self):
        truth = GEN["model"](5, 0, 2, False, 6, 4)
        self.assertEqual(truth["enabled"], [["passed", 3, True]])
        self.assertEqual(truth["disabled"], [["skipped", 4, False]])


if __name__ == "__main__":
    unittest.main()
