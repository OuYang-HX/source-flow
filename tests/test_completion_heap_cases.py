"""Static checks on hand-traced drawing cards. No Java or solver execution."""

import unittest

from evaluation.quality.completion_heap_cases import cases


# Each pair describes false then true. A dash means the marker was not
# reached, D means different allocations, S means the same allocation.
_TRACES = {
    "calibration": {
        "borrow-brush": "DS", "skip-wash": "D-", "ink-well": "SD", "mix-colors": "SS",
        "catch-drop": "-S", "rinse-tip": "SD", "close-tray": "S-", "dot-row": "DS",
        "stripe-row": "SD", "stamp-pair": "DD",
    },
    "heldout": {
        "nested-well": "DS", "lift-layer": "SD", "carry-spill": "-D", "save-sketch": "S-",
        "split-wash": "SD", "framed-dots": "DS", "striped-banner": "SS",
        "broken-stencil": "D-", "brush-rack": "DD", "blend-spots": "DS",
    },
}
_GUARDS = {
    "calibration": {"custom-spill", "guest-brush", "long-border", "endless-spiral"},
    "heldout": {"custom-smudge", "guest-palette", "long-fringe", "endless-swirl"},
}


class CompletionHeapCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 28)
        for field in ("id", "family", "source"):
            self.assertEqual(len({row[field] for row in rows}), 28)
        for split, traces in _TRACES.items():
            part = [row for row in rows if row["split"] == split]
            self.assertEqual({r["family"] for r in part if r["group"] == "regular"}, set(traces))
            self.assertEqual({r["family"] for r in part if r["group"] == "guard"}, _GUARDS[split])

    def test_hand_traces(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertEqual(set(row), {"id", "split", "family", "source", "reached", "equal", "group"})
                if row["group"] == "guard":
                    self.assertIsNone(row["reached"])
                    self.assertIsNone(row["equal"])
                    continue
                trace = _TRACES[row["split"]][row["family"]]
                self.assertTrue(row["reached"])
                self.assertEqual(row["reached"], [i for i, code in enumerate(trace) if code != "-"])
                self.assertEqual(row["equal"], [i for i, code in enumerate(trace) if code == "S"])
                self.assertTrue(all(type(i) is int for i in row["reached"] + row["equal"]))

    def test_marker_scope(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                source = row["source"]
                prefix = ("class Palette {\n    static void draw(boolean flag) {\n"
                          "        Paint left = new Paint();\n        Paint right = new Paint();\n")
                self.assertTrue(source.startswith(prefix))
                self.assertEqual(source.count("class Paint {"), 1)
                marker = "boolean mark = flag;"
                self.assertEqual(source.count(marker), 1)
                self.assertIn(marker, [line.strip() for line in source.splitlines()])
                depth = 0
                for line in source.splitlines():
                    if line.strip() == marker:
                        self.assertGreaterEqual(depth, 2)
                    depth += line.count("{") - line.count("}")
                    self.assertGreaterEqual(depth, 0)
                self.assertEqual(depth, 0)
                self.assertLess(source.index(marker), source.index("\n    }\n"))
