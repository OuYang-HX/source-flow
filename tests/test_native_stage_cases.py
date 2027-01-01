"""Mechanical checks on native renderings, without executing any drawing."""

import re
import unittest
from collections import Counter
from itertools import product

from evaluation.quality.native_stage_cases import cases
from evaluation.quality.stage_slots_cases import cases as original_cases


_LANGS = {"c": "c", "cpp": "cpp", "rust": "rs"}
_SLOTS = {"indexed": ("a[0]", "a[1]"), "fields": ("a.red", "a.blue")}
_DISPLAYS = {"motion": "showMotion", "steps": "showSteps"}


class NativeStageCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 144)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 144)
        self.assertEqual(Counter(r["storage"] for r in rows), {"indexed": 72, "fields": 72})
        for lang, storage, model, split in product(_LANGS, _SLOTS, _DISPLAYS,
                                                   ("calibration", "heldout")):
            part = [r for r in rows if (r["language"], r["storage"], r["model"], r["split"])
                    == (lang, storage, model, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"changes": 2, "stable": 2, "unknown": 2})
            self.assertEqual(len({r["family"] for r in part}), 6)

    def test_shared_cards(self):
        originals = {(r["split"], r["model"], r["family"]): r for r in original_cases()
                     if r["language"] == "javascript"}
        for row in cases():
            with self.subTest(drawing=row["id"]):
                original = originals[row["split"], row["model"], row["family"]]
                self.assertEqual(set(row), set(original))
                for key in ("entry", "inputMask", "outputMask", "expected", "group",
                            "dependencies", "table"):
                    self.assertEqual(row[key], original[key])
                source = row["source"]
                self.assertEqual(re.findall(r"[xyz] > 0", source),
                                 re.findall(r"[xyz] > 0", original["source"]))
                if row["expected"] == "unknown":
                    if row["family"].startswith("borrowed-"):
                        self.assertIn(" = lend(", source)
                    elif row["storage"] == "fields":
                        self.assertIn(" = chooseInk(", source)
                    elif row["language"] == "rust":
                        self.assertRegex(source, r"a\[[xyz] as usize\] = ")
                    else:
                        self.assertRegex(source, r"a\[[xyz]\] = ")
                    continue
                # Compare both branch bodies as text after mapping the fields back to slots.
                normalized = source.replace("a.red", "a[0]").replace("a.blue", "a[1]")
                self.assertEqual(normalized.split("> 0", 1)[1].split("{", 1)[1],
                                 original["source"].split("> 0", 1)[1].split("{", 1)[1].rstrip() + "\n")
                initial = re.search(r"const a = \[(.*)\];", original["source"]).group(1)
                first, second = initial.split(", ")
                if row["language"] == "rust":
                    literal = (f"[{initial}]" if row["storage"] == "indexed"
                               else f"Paint {{ red: {first}, blue: {second} }}")
                else:
                    literal = "{" + initial + "}"
                self.assertIn(" = " + literal + ";", source)

    def test_bytes(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                self.assertTrue(row["id"].startswith(row["storage"] + "-"))
                self.assertEqual(row["file"], "Sketch." + _LANGS[row["language"]])
                slots = _SLOTS[row["storage"]]
                args = slots[0] if row["model"] == "motion" else ", ".join(slots)
                call = f'{_DISPLAYS[row["model"]]}({args})'.encode()
                data = row["source"].encode()
                self.assertEqual(data.count(call), 1)
                self.assertEqual(row["start"], data.index(call))
                self.assertEqual(data[row["start"]:row["end"]], call)
                self.assertEqual(data[row["end"]:], b";\n}\n")
