"""Check the independent hierarchy lesson packet without invoking an analyzer."""

import unittest

from evaluation.quality.hierarchy_cases import cases


class HierarchyCasesTest(unittest.TestCase):
    def test_lesson_inventory_and_labels(self):
        lessons = cases()
        self.assertEqual(len(lessons), 24)
        self.assertEqual(len({c["id"] for c in lessons}), 24)
        self.assertEqual(len({tuple(sorted(c["files"].items())) for c in lessons}), 24)
        for split in ("calibration", "heldout"):
            group = [c for c in lessons if c["split"] == split]
            self.assertEqual(len(group), 12)
            self.assertEqual(sum(c["expected"] == "unknown" for c in group), 4)
            self.assertEqual({c["family"] for c in group if c["equalRows"] is not None},
                             {"inheritance", "interface", "override"})
            allowed = {"must": [[0, 1]], "distinct": [[]], "may": [[0], [1]], "unknown": [None]}
            self.assertEqual({c["expected"] for c in group}, set(allowed))
            for c in group:
                self.assertIn(c["equalRows"], allowed[c["expected"]], c["id"])
            self.assertIn([0], [c["equalRows"] for c in group])
            self.assertIn([1], [c["equalRows"] for c in group])

    def test_observation_and_package(self):
        for c in cases():
            with self.subTest(lesson=c["id"]):
                for path, source in c["files"].items():
                    name = path.removeprefix("studio/").removesuffix(".java")
                    self.assertRegex(source, rf"^package studio;\n(class|interface) {name}\b")
                canvas = c["files"][c["file"]].encode("utf-8")
                self.assertEqual(canvas[c["start"]:c["end"]], b"inspect()")
                self.assertRegex(canvas[c["end"]:], rb"^;\s*}\s*}\s*$")
                before = canvas[:c["start"]]
                self.assertIn(b"static void paint(boolean turn)", before)
                self.assertEqual(before.count(b"boolean "), 1)
                for name in (b"left", b"right"):
                    self.assertEqual(before.count(b"Ink " + name + b" = "), 1)

    def test_packets_are_independent(self):
        original = cases()
        edited = cases()
        edited[0]["files"].clear()
        edited[0]["equalRows"].clear()
        self.assertEqual(cases(), original)
        self.assertEqual(edited[1:], original[1:])
