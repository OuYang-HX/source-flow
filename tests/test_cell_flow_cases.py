"""Mechanical checks on the classroom annotations, independent of the analysis."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.cell_flow_cases import cases


_LANGS = {"java": "java", "python": "py", "javascript": "js",
          "typescript": "ts", "tsx": "tsx", "arkts": "ets"}
_MASKS = {
    "calibration": {
        "next-cell": [1], "old-copy": [1], "blank": [0], "shared-pad": [2],
        "moving-mark": None, "borrowed-pad": None,
    },
    "heldout": {
        "second-pad": [1], "restored-tint": [5], "new-copy": [4], "mixed-wash": [6],
        "moving-sample": None, "borrowed-color": None,
    },
}


class CellFlowCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 72)
        for field in ("source", "id"):
            self.assertEqual(len({row[field] for row in rows}), 72)
        for lang, split in product(_LANGS, _MASKS):
            part = [r for r in rows if (r["language"], r["split"]) == (lang, split)]
            self.assertEqual({r["family"]: r["dependencies"] for r in part}, _MASKS[split])
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_roles(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                self.assertEqual(row["file"], "Sketch." + _LANGS[row["language"]])
                self.assertEqual((row["model"], row["entry"], row["inputMask"], row["outputMask"]),
                                 ("redact", "sketch", 1, 1))
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                else:
                    label = "present" if deps[0] & 1 else "absent"
                    self.assertEqual((row["expected"], row["group"]), (label, "regular"))

    def test_final_call_bytes(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode("utf-8")
                call = (b"exhibit(sample)" if row["family"] in {"old-copy", "new-copy"}
                        else b"exhibit(board[0])")
                start, end = row["start"], row["end"]
                self.assertEqual(data.count(b"exhibit("), 2)
                self.assertEqual(start, data.rindex(b"exhibit("))
                self.assertEqual(data[start:end], call)
                suffix = {"python": b"\n", "java": b";\n    }\n}\n"}
                self.assertEqual(data[end:], suffix.get(row["language"], b";\n}\n"))
