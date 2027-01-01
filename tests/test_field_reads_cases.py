"""Independent mechanical checks on the hand-labelled classroom cards."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.field_reads_cases import cases


_LANGS = {"java": "java", "python": "py", "javascript": "js", "typescript": "ts",
          "tsx": "tsx", "arkts": "ets", "go": "go"}
_DISPLAYS = {"notice": "notifyInk", "debug": "debugInk"}
_MASKS = {
    ("calibration", "notice"): {
        "tint-error": [1], "edge-error": [1], "plain-edge": [2], "corrected-tint": [4],
        "unlisted-tint": None, "loaned-card": None,
    },
    ("calibration", "debug"): {
        "old-tint": [1], "edge-change": [3], "old-edge": [2], "new-tint": [6],
        "mixed-sample": None, "loaned-sample": None,
    },
    ("heldout", "notice"): {
        "spare-card": [1], "shared-edge": [5], "shared-tint": [2], "blank-edge": [0],
        "unlisted-edge": None, "borrowed-edge": None,
    },
    ("heldout", "debug"): {
        "archived-tint": [5], "restored-edge": [1], "archived-edge": [6], "spare-sample": [4],
        "mixed-edge": None, "borrowed-tint": None,
    },
}


class FieldReadsCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 168)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 168)
        for lang, (split, model) in product(_LANGS, _MASKS):
            part = [r for r in rows if (r["language"], r["split"], r["model"])
                    == (lang, split, model)]
            self.assertEqual({r["family"]: r["dependencies"] for r in part}, _MASKS[split, model])
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_roles_and_shape(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                lang, source = row["language"], row["source"]
                self.assertEqual(row["file"], "Sketch." + _LANGS[lang])
                self.assertEqual((row["entry"], row["inputMask"], row["outputMask"]),
                                 ("sketch", 1, 1))
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                else:
                    label = "present" if deps[0] & 1 else "absent"
                    self.assertEqual((row["expected"], row["group"]), (label, "regular"))
                self.assertEqual("sample" in source, row["model"] == "debug")
                if lang == "java":
                    self.assertIn("class Pad { int tint; int edge; }\nclass Sketch {", source)
                    self.assertIn("Pad pad = new Pad();\n        pad.tint = x;\n        pad.edge = y;",
                                  source)
                elif lang in ("go", "python"):
                    prefix = "pad := map[string]int" if lang == "go" else "pad = "
                    self.assertIn(prefix + '{"tint": x, "edge": y}', source)
                    self.assertNotIn("pad.", source)
                else:
                    self.assertIn("const pad = {tint: x, edge: y};", source)

    def test_whole_call(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode("utf-8")
                prefix = (_DISPLAYS[row["model"]] + "(").encode()
                start, end = row["start"], row["end"]
                self.assertEqual(data.count(prefix), 2)
                self.assertEqual(start, data.rindex(prefix))
                self.assertEqual(data[start:end], data[start:].splitlines()[0].removesuffix(b";"))
                self.assertRegex(data[start + len(prefix):end], rb"^[^(),\n]+\)$")
