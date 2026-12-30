import json
import os
import runpy
import tempfile
import unittest
from collections import Counter
from pathlib import Path

QUALITY = Path(__file__).resolve().parents[1] / "evaluation" / "quality"
REGISTER = runpy.run_path(str(QUALITY / "lesson_groups.py"))["register"]
FROZEN = json.loads((QUALITY / "results/lesson_groups/registration.json").read_text())


class LessonGroups(unittest.TestCase):
    def test_all_declarations(self):
        rows = FROZEN["cases"]
        self.assertEqual(len({r["number"] for r in rows}), 34)
        self.assertEqual(len({r["path"] for r in rows}), 34)
        self.assertEqual(len(rows), 34)
        for family in ("false", "length"):
            cases = [r for r in rows if r["family"] == family]
            self.assertEqual(sorted(r["variant"] for r in cases), [f"{i:02}" for i in range(1, 18)])
            self.assertEqual(Counter(m["label"] for r in cases for m in r["methods"]),
                             {True: 17, False: 30, None: 36})
        for row in rows:
            end = 0
            for m in row["methods"]:
                self.assertLessEqual(end, m["start_byte"])
                self.assertLess(m["start_byte"], m["end_byte"])
                end = m["end_byte"]
                self.assertIs(m["label"], {"bad": True, "good1": False, "good2": False}.get(m["name"]))
                if m["label"] is True:
                    self.assertTrue(m["start_line"] <= row["flaw_line"] <= m["end_line"])

    def test_wrong_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "empty.zip"
            path.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "archive"):
                REGISTER(path)

    @unittest.skipUnless(os.environ.get("JULIET_JAVA_ZIP"), "requires pinned SARD 111")
    def test_registration(self):
        self.assertEqual(REGISTER(Path(os.environ["JULIET_JAVA_ZIP"])), FROZEN)
