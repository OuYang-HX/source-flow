"""Read the classroom source as text and check the hand-written row lists."""
from collections import Counter
import re
import unittest

from evaluation.quality.replace_cases import cases


class ReplaceCases(unittest.TestCase):
    def test_population(self):
        rows = cases()
        self.assertEqual(len(rows), 180)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), len(rows))
        languages = "java javascript typescript tsx arkts python go".split()
        cells = {"collapse": languages, "first": languages[1:], "partial": languages[-2:]}
        counts = Counter((r["model"], r["language"], r["split"], r["expected"]) for r in rows)
        self.assertEqual(counts, {
            (model, lang, split, outcome): 2
            for model, langs in cells.items() for lang in langs
            for split in ("calibration", "heldout")
            for outcome in ("present", "absent", "unknown")
        })
        for model, langs in cells.items():
            for lang in langs:
                group = [r for r in rows if (r["model"], r["language"]) == (model, lang)]
                self.assertEqual(sum(r["matching"] == [0, 1] for r in group), 2)
                self.assertCountEqual([r["family"] for r in group if r["group"] == "protection"],
                                      ["empty", "search", "replacement", "external"])

    def test_printed_labels(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                self.check_label(row)

    def check_label(self, row):
        source, lang, model = row["source"], row["language"], row["model"]
        raw = source.encode("ascii")
        self.assertEqual(row["token"], "::")
        self.assertEqual(source.count("paint("), 1)
        self.assertEqual(raw[row["start"]:row["end"]], b"paint(out)")
        self.assertEqual(raw[row["argStart"]:row["argEnd"]], b"out")
        self.assertEqual(row["argStart"], row["start"] + 6)
        self.assertEqual(row["argEnd"], row["end"] - 1)
        self.assertRegex(source, r'paint\(out\);?\s*(?:}\s*){0,2}\Z')
        night, day = re.split(r'\bif (?:day:|day \{|\(day\) \{)', source)
        values = []
        for part in (night, day):
            value, = re.findall(r'\blabel :?= "([a-z:]+)"', part)
            values.append(value)
        self.assertNotEqual(*values)
        expr, = re.findall(r'\bout :?= ([^;\n]+);?\n    paint\(out\)', day)
        limit = {"collapse": -1, "first": 1, "partial": 2}[model]
        if lang == "go":
            self.assertIn('\nimport "strings"\n', source)
            head = "strings.ReplaceAll(" if limit < 0 else "strings.Replace("
            self.assertTrue(expr.startswith(head))
            value, *parts = expr[len(head):-1].rsplit(", ", 3 if limit > 0 else 2)
        else:
            method = ".replace(" if limit > 0 or lang in ("python", "java") else ".replaceAll("
            value, args = expr[:-1].split(method)
            parts = args.split(", ")
        self.assertTrue(expr.endswith(")"))
        old, new, *counts = parts
        counted = limit > 0 and lang in ("python", "go")
        if row["group"] == "protection":
            guard = row["family"]
            if guard == "empty":
                self.assertEqual(old, '""')
            elif guard == "search":
                self.assertEqual(old, "swatch()")
            elif guard == "replacement":
                self.assertEqual(new, "shade()")
            elif counted:
                self.assertEqual(counts, ["limit()"])
            else:
                self.assertEqual(value, "tint(label, day)")
            self.assertEqual((row["expected"], row["matching"]), ("unknown", None))
            return
        self.assertEqual(row["group"], "regular")
        self.assertEqual(value, "label")
        self.assertEqual(counts, [str(limit)] if counted else [])
        self.assertRegex(old, r'^"[a-z:]+"$')
        self.assertRegex(new, r'^"[a-z]*"$')
        old, new = old[1:-1], new[1:-1]
        self.assertEqual(row["family"], "substitution" if new else "deletion")
        if limit < 0:
            self.assertEqual(new, "")
            self.assertTrue(all("::" not in v for v in values))
        else:
            self.assertEqual(old, "::")
        final = [new.join(v.split(old, limit)) for v in values]
        hits = [i for i, text in enumerate(final) if "::" in text]
        if limit > 0:
            self.assertEqual(hits, [i for i, v in enumerate(values) if v.count("::") > limit])
        self.assertEqual(row["matching"], hits)
        self.assertEqual(row["expected"], "present" if hits else "absent")
