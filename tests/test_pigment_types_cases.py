"""Mechanical checks on the pigment lesson annotations."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.pigment_types_cases import cases


_LANGS = "java javascript typescript tsx arkts python go c cpp rust".split()
_ALLOWED = {"kind": 1, "convert": 4, "variant": 12}
_WIDTH = {"kind": 2, "convert": 4, "variant": 5}


class PigmentTypesCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 360)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), 360)
        for lang, model, split in product(_LANGS, _ALLOWED, ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["model"], r["split"])
                    == (lang, model, split)]
            self.assertEqual(len({r["family"] for r in part}), 6)
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_final_call(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                data = row["source"].encode()
                start, end = row["start"], row["end"]
                self.assertEqual(start, data.rindex(b"color("))
                self.assertGreater(start, data.index(b"paint("))
                self.assertRegex(data[start:end], rb"^color\([a-z]+\)$")
                self.assertIn(data[end:end + 1], (b";", b"\n"))
                self.assertFalse(data[end:].strip(b"; \n}"))

    def test_states(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                model, options, state = row["model"], row["options"], row["state"]
                self.assertEqual(options["allowed"], _ALLOWED[model])
                width = _WIDTH[model]
                for event, targets in options["transitions"].items():
                    self.assertIn(event + "(", row["source"])
                    self.assertEqual(len(targets), width)
                    self.assertTrue(all(t in range(width) for t in targets))
                if state is None:
                    self.assertEqual((row["group"], row["expected"]), ("protection", "unknown"))
                    continue
                self.assertIn(state, range(width))
                expected = "absent" if (1 << state) & _ALLOWED[model] else "present"
                self.assertEqual((row["group"], row["expected"]), ("regular", expected))
