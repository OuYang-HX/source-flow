"""Static packet checks for hand-labelled drawing exercises."""

from collections import Counter
import unittest

from evaluation.quality.mixed_heap_cases import cases


class MixedHeapCasesTest(unittest.TestCase):
    def test_inventory_and_truth_rows(self):
        lessons = cases()
        self.assertEqual(len(lessons), 24)
        self.assertEqual(len({c["id"] for c in lessons}), 24)
        self.assertEqual(len({tuple(sorted(c["files"].items())) for c in lessons}), 24)
        families = {"array", "array-list", "linked-list", "map"}
        labels = {"must": [[0, 1]], "distinct": [[]], "may": [[0], [1]], "unknown": [None]}
        for split in ("calibration", "heldout"):
            group = [c for c in lessons if c["split"] == split]
            self.assertEqual({c["expected"] for c in group}, set(labels))
            for c in group:
                self.assertIn(c["equalRows"], labels[c["expected"]], c["id"])
            for protected, count in ((False, 2), (True, 1)):
                inventory = Counter(c["family"] for c in group if (c["equalRows"] is None) == protected)
                self.assertEqual(inventory, {family: count for family in families})
            for rows in ([0], [1]):
                self.assertIn(rows, [c["equalRows"] for c in group])

    def test_named_receiver_and_observation(self):
        imports = {"array-list": "ArrayList", "linked-list": "LinkedList", "map": "HashMap"}
        for c in cases():
            with self.subTest(lesson=c["id"]):
                canvas = c["files"][c["file"]].encode("utf-8")
                self.assertEqual(canvas[c["start"]:c["end"]], b"inspect()")
                self.assertRegex(canvas[c["end"]:], rb"^;\s*}\s*}\s*$")
                before = canvas[:c["start"]].decode("utf-8")
                self.assertIn("static void paint(boolean turn)", before)
                self.assertEqual(before.count("boolean "), 1)
                for name in ("left", "right"):
                    self.assertEqual(before.count(f"Ink {name} = "), 1)
                if c["family"] != "array":
                    self.assertIn(f'import java.util.{imports[c["family"]]};', before)
                if c["equalRows"] is None:
                    continue
                definitions = "\n".join(c["files"].values())
                self.assertRegex(definitions, r"extends Roller|implements Stencil")
                self.assertRegex(before, r"new (Plain|Edge|Window|Tile)\(")
                self.assertRegex(
                    before,
                    r'(Roller|Stencil) tool = rack(\[[01]\]|\.get\(([01]|"[a-z]+")\));'
                    r'.*Ink (left|right) = tool\.(roll|fill)\(',
                )

    def test_fresh_packets(self):
        original = cases()
        edited = cases()
        edited[0]["files"].clear()
        edited[0]["equalRows"].clear()
        self.assertEqual(cases(), original)
        self.assertEqual(edited[1:], original[1:])
