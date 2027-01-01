"""Independent mechanical checks on inert classroom token records."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.studio_steps_cases import cases


_LANGS = "java javascript typescript tsx arkts python go c cpp rust".split()
_RULES = {
    "gate": (2, {"approve": [1, 1], "amend": [0, 0]}),
    "stages": (4, {"draft": [1, 1, 1], "tint": [0, 2, 2]}),
    "spec": (4, {"prime": [1, 1, 1, 1], "glaze": [3, 2, 3, 3]}),
}
_STATES = {
    0: {"waiting", "changed-plan", "other-signature", "replacement",
        "no-outline", "second-sheet", "other-paper"},
    1: {"signed-plan", "shared-signature", "selected-signature", "saved-signature",
        "new-outline", "split-work", "reset-coat"},
    2: {"finished-sheet", "shared-sheet", "old-sheet", "selected-sheet",
        "one-glaze", "fresh-base", "selected-paper", "saved-coat"},
    3: {"bare-glaze", "extra-glaze"},
}


class StudioStepsCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 360)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 360)
        for lang, model, split in product(_LANGS, _RULES, ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["model"], r["split"])
                    == (lang, model, split)]
            self.assertEqual(len({r["family"] for r in part}), 6)
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})
        for state, names in _STATES.items():
            self.assertEqual(Counter(r["family"] for r in rows if r["state"] == state),
                             {name: 10 for name in names})

    def test_options_and_labels(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                allowed, transitions = _RULES[row["model"]]
                self.assertEqual(row["options"], {
                    "model": "typestate", "acquire": "issue", "release": "retire",
                    "use": "color", "allowed": allowed, "transitions": transitions,
                })
                state = row["state"]
                if state is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                    continue
                self.assertIn(row["family"], _STATES[state])
                self.assertTrue(all(state in range(len(t)) for t in transitions.values()))
                expected = "absent" if allowed & (1 << state) else "present"
                self.assertEqual((row["expected"], row["group"]), (expected, "regular"))

    def test_final_color(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode()
                start, end = row["start"], row["end"]
                self.assertLess(data.index(b"paint("), start)
                self.assertEqual(start, data.rindex(b"color("))
                self.assertRegex(data[start:end], rb"^color\([abc]\)$")
                self.assertIn(data[end:end + 1], (b";", b"\n"))
                self.assertNotIn(b"(", data[end:])
                if row["language"] == "rust" and row["family"] in {
                    "replacement", "saved-signature", "old-sheet", "saved-coat",
                }:
                    self.assertIn(b"let mut a = issue(", data)
