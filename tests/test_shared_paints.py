"""Check the hand labels and UTF-8 anchors without running any drawing."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.shared_paints import cases


_FILES = {"java": "java", "python": "py", "go": "go", "javascript": "js",
          "typescript": "ts", "tsx": "tsx", "arkts": "ets"}
_LABELS = {
    "calibration": {
        "direct": "same", "through-tray": "same", "fresh-paint": "separate",
        "new-palette": "separate", "borrowed-view": None, "borrowed-palette": None,
    },
    "heldout": {
        "saved-row": "nested", "inserted-row": "nested", "separate-rows": "separate",
        "replaced-row": "separate", "uncertain-row": None, "borrowed-row": None,
    },
}


class SharedPaintsTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 168)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), 168)
        for lang, model, split in product(_FILES, ("argument", "return"), _LABELS):
            part = [r for r in rows if (r["language"], r["model"], r["split"])
                    == (lang, model, split)]
            self.assertEqual({r["family"]: r["relation"] for r in part}, _LABELS[split])
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})
            self.assertEqual(Counter(r["group"] for r in part), {"regular": 4, "protection": 2})

    def test_anchors_and_relations(self):
        labels = {"same": "present", "nested": "present", "separate": "absent", None: "unknown"}
        for row in cases():
            with self.subTest(card=row["id"]):
                lang = row["language"]
                self.assertEqual(row["file"], "Scene." + _FILES[lang])
                self.assertEqual(row["expected"], labels[row["relation"]])
                self.assertEqual(row["group"], "regular" if row["relation"] else "protection")
                data = row["source"].encode()
                origin, stop = row["originStart"], row["originEnd"]
                self.assertEqual(origin, data.index(b"palette"))
                self.assertEqual(data[origin:stop], b"palette")
                self.assertIn(b" = " if lang != "go" else b" := ", data[stop:].splitlines()[0])
                start, end = row["start"], row["end"]
                self.assertLess(stop, start)
                suffix = b"" if lang in ("python", "go") else b";"
                if row["model"] == "argument":
                    self.assertEqual(data[start:end], b"show(view)")
                    self.assertTrue(data[end:].startswith(suffix + b"\n"))
                else:
                    self.assertEqual(data[start:end], b"return view" + suffix)
                    self.assertTrue(data[end:].startswith(b"\n"))
                self.assertFalse(data[end:].strip(b" ;\n}"))
