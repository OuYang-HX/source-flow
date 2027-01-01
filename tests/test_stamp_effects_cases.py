"""Check inert stamp cards and their hand-written observation metadata."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.stamp_effects_cases import cases


_LANGS = "java python javascript typescript tsx arkts go".split()
_ROLES = {"role": ("fields", "approvedCount"), "extra": ("indexed", "trustedItem"),
          "workspace": ("fields", "studioB")}


class StampEffectsCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 252)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), 252)
        for lang, model, split in product(_LANGS, _ROLES, ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["model"], r["split"])
                    == (lang, model, split)]
            self.assertEqual(len({r["family"] for r in part}), 6)
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_observation(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                storage, display = _ROLES[row["model"]]
                self.assertEqual(row["storage"], storage)
                data = row["source"].encode()
                start, end = row["start"], row["end"]
                self.assertEqual(start, data.rindex((display + "(").encode()))
                self.assertGreater(start, data.index(b"sketch("))
                if storage == "indexed":
                    slots = ("[0]", "[1]")
                elif row["language"] in ("python", "go"):
                    slots = ('["face"]', '["edge"]')
                else:
                    slots = (".face", ".edge")
                self.assertIn(data[start:end], {
                    f"{display}({name}{slot})".encode()
                    for name, slot in product(("pad", "other"), slots)
                })
                self.assertFalse(data[end:].strip(b";\n }"))

    def test_labels(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertEqual((row["entry"], row["inputMask"], row["outputMask"]),
                                 ("sketch", 1, 1))
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["group"], row["expected"]), ("protection", "unknown"))
                    continue
                self.assertIn(deps, ([1], [2], [4]))
                self.assertEqual(row["group"], "regular")
                self.assertEqual(row["expected"], "present" if deps == [1] else "absent")
                if row["model"] == "role" and row["expected"] == "absent":
                    self.assertEqual(deps, [2])
