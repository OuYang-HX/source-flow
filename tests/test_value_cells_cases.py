"""Check the hand-labelled inventory and byte ranges without running any sketch."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.value_cells_cases import cases


_LANGS = {"go": "go", "rust": "rs", "c": "c", "cpp": "cpp"}
_MASKS = {
    "calibration": {
        "separate-pad": [1], "early-sample": [1], "replace": [2], "blank": [0],
        "chosen-cell": None, "chosen-color": None,
    },
    "heldout": {
        "first-proof": [1], "restore": [1], "late-sample": [4], "second-proof": [2],
        "moving-proof": None, "moving-copy": None,
    },
}


class ValueCellsCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 48)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 48)
        for lang, split in product(_LANGS, _MASKS):
            part = [r for r in rows if (r["language"], r["split"]) == (lang, split)]
            masks = _MASKS[split].copy()
            if lang == "go":
                if split == "calibration":
                    masks["shared-pad"] = masks.pop("replace")
                else:
                    masks["shared-restore"] = masks.pop("restore")
            self.assertEqual({r["family"]: r["dependencies"] for r in part}, masks)
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_roles_and_copy_forms(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                lang, source = row["language"], row["source"]
                self.assertEqual(row["file"], "Sketch." + _LANGS[lang])
                self.assertEqual((row["model"], row["entry"], row["inputMask"], row["outputMask"]),
                                 ("redact", "sketch", 1, 1))
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                    self.assertIn("& 1]", source)
                else:
                    label = "present" if deps[0] & 1 else "absent"
                    self.assertEqual((row["expected"], row["group"]), (label, "regular"))
                if lang == "go":
                    shared = row["family"] in {"shared-pad", "shared-restore"}
                    self.assertIn("a := []int" if shared else "a := [3]int", source)
                if "b[" in source:
                    copy = {"go": "b := a", "rust": "let mut b = a"}.get(
                        lang, "int b[3] = {a[0], a[1], a[2]}")
                    self.assertIn(copy, source)

    def test_call_bytes(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode("utf-8")
                family = row["family"]
                argument = "a[0]"
                if family in {"early-sample", "late-sample"}:
                    argument = "sample"
                elif family in {"first-proof", "second-proof", "moving-proof"}:
                    argument = "b[0]"
                start, end = row["start"], row["end"]
                self.assertEqual(data.count(b"exhibit("), 2)
                self.assertEqual(start, data.rindex(b"exhibit("))
                self.assertEqual(data[start:end], f"exhibit({argument})".encode())
                self.assertEqual(data[end:], b"\n}\n" if row["language"] == "go" else b";\n}\n")
