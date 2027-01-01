"""Check inert classroom fixtures independently of any analysis."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.field_pass_cases import cases


_LANGS = {"java": "java", "python": "py", "javascript": "js", "typescript": "ts",
          "tsx": "tsx", "arkts": "ets", "go": "go"}
_ROLES = {"error": ("indexed", "showError"), "card": ("fields", "publicCard")}
_MASKS = {
    ("calibration", "error"): {
        "first-number": [1], "copied-number": [1], "second-number": [2], "cleared-number": [0],
        "uncertain-clear": None, "loan-before-report": None,
    },
    ("calibration", "card"): {
        "badge-sample": [1], "paint-total": [3], "public-total": [6], "rank-sample": [4],
        "uncertain-badge": None, "loan-before-copy": None,
    },
    ("heldout", "error"): {
        "wrong-slot": [1], "shifted-number": [1], "fixed-slot": [4], "last-number": [2],
        "uncertain-shift": None, "loan-before-relay": None,
    },
    ("heldout", "card"): {
        "badge-in-paint": [5], "forwarded-badge": [3], "replaced-badge": [6], "forwarded-rank": [4],
        "uncertain-paint": None, "loan-before-total": None,
    },
}


class FieldPassCasesTest(unittest.TestCase):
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

    def test_roles(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                self.assertEqual(row["file"], "Sketch." + _LANGS[row["language"]])
                self.assertEqual(row["storage"], _ROLES[row["model"]][0])
                self.assertEqual((row["entry"], row["inputMask"], row["outputMask"]),
                                 ("sketch", 1, 1))
                deps = row["dependencies"]
                if deps is None:
                    self.assertEqual((row["expected"], row["group"]), ("unknown", "protection"))
                    self.assertIn(" > 0", row["source"])
                else:
                    label = "present" if deps[0] & 1 else "absent"
                    self.assertEqual((row["expected"], row["group"]), (label, "regular"))

    def test_reader_call_bytes(self):
        for row in cases():
            with self.subTest(drawing=row["id"]):
                data = row["source"].encode("utf-8")
                prefix = (_ROLES[row["model"]][1] + "(").encode()
                start, end = row["start"], row["end"]
                self.assertEqual(data.count(prefix), 2)
                self.assertEqual(start, data.rindex(prefix))
                self.assertEqual(data[start:end], data[start:].splitlines()[0].removesuffix(b";"))
                self.assertRegex(data[start + len(prefix):end], rb"^[^(),\n]+\)$")
                self.assertLess(data.index(b"report("), start)
                self.assertLess(end, data.index(b"sketch("))
                self.assertEqual(data.count(b"report("), 2)
                caller = data[data.index(b"sketch("):]
                self.assertRegex(caller, rb"(report|forward)\((pad|other)\)")
                if b"forward(" in caller:
                    self.assertIn(b"report(sheet)", data)
