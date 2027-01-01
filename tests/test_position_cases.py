"""Verify printed labels by inspecting character positions without running snippets."""
from collections import Counter
import re
import unittest

from evaluation.quality.position_cases import cases


class PositionCases(unittest.TestCase):
    def test_population(self):
        rows = cases()
        self.assertEqual(len(rows), 168)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), len(rows))
        languages = "java javascript typescript tsx arkts python go".split()
        counts = Counter((r["model"], r["language"], r["split"], r["expected"]) for r in rows)
        self.assertEqual(counts, {
            (model, lang, split, outcome): 2
            for model in ("relative", "absolute") for lang in languages
            for split in ("calibration", "heldout")
            for outcome in ("present", "absent", "unknown")
        })
        for model, special in (("relative", "method"), ("absolute", "dynamic")):
            for lang in languages:
                group = [r for r in rows if (r["model"], r["language"]) == (model, lang)]
                self.assertCountEqual([r["family"] for r in group if r["group"] == "protection"],
                                      ["source", "transform", special, "suffix"])
                self.assertCountEqual([r["matching"] for r in group if r["expected"] == "present"],
                                      [[0], [1], [0, 1], [0, 1]])

    def test_printed_labels(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                self.check_label(row)

    def check_label(self, row):
        source, lang = row["source"], row["language"]
        raw = source.encode("ascii")
        self.assertEqual(source.count("paint("), 1)
        self.assertEqual(raw[row["start"]:row["end"]], b"paint(out)")
        self.assertEqual(raw[row["argStart"]:row["argEnd"]], b"out")
        self.assertEqual(row["argStart"], row["start"] + 6)
        self.assertEqual(row["argEnd"], row["end"] - 1)
        self.assertRegex(source, r'paint\(out\);?\s*(?:}\s*){0,2}\Z')
        night, day = re.split(r'\bif (?:day:|day \{|\(day\) \{)', source)
        relative = row["model"] == "relative"
        self.assertEqual(row["token"], " " if relative else "~")
        values = []
        for part in (night, day):
            value, = re.findall(r'\blabel :?= "([^"]+)"', part)
            self.assertRegex(value, r'^[a-z ]+$' if relative else r'^[a-z~]+$')
            values.append(value)
        self.assertNotEqual(*values)
        expr, = re.findall(r'\bout :?= ([^;\n]+);?\n    paint\(out\)', day)
        if lang == "go":
            self.assertEqual('import "strings"\n' in source, relative and row["family"] != "method")
        if row["group"] == "protection":
            guard = row["family"]
            if guard == "source":
                self.assertIn("swatch(label, day)", expr)
            elif guard == "transform":
                self.assertRegex(expr, r"^tint\(.+, day\)$")
            elif guard == "suffix":
                self.assertTrue(expr.endswith(" + accent(day)"))
            elif relative:
                self.assertEqual(expr, "brush.trim(label)")
            else:
                self.assertIn("edge(day)", expr)
            self.assertEqual((row["expected"], row["matching"]), ("unknown", None))
            return
        self.assertEqual(row["group"], "regular")
        if relative:
            method = {"go": "strings.TrimSpace(label)", "python": "label.strip()"}
            self.assertEqual(expr, method.get(lang, "label.trim()"))
            self.assertEqual(row["family"], "trim")
            # An interior space has a letter on each side, possibly at a distance.
            hits = [i for i, text in enumerate(values) if re.search(r"[a-z] +[a-z]", text)]
        else:
            if lang in ("python", "go"):
                pattern = r"label\[:(\d+)\] \+ label\[(\d+):\]"
            else:
                method = "substring" if lang == "java" else "slice"
                pattern = rf"label\.{method}\(0, (\d+)\) \+ label\.{method}\((\d+)\)"
            match = re.fullmatch(pattern, expr)
            self.assertIsNotNone(match)
            cut, resume = map(int, match.groups())
            self.assertEqual(cut, 2 if row["split"] == "calibration" else 3)
            self.assertEqual(resume, cut + 1)
            self.assertEqual(row["family"], "third" if cut == 2 else "fourth")
            hits = []
            for i, text in enumerate(values):
                self.assertGreater(len(text), resume)
                markers = {j for j, char in enumerate(text) if char == "~"}
                self.assertEqual(len(markers - {cut}), text.count("~") - int(text[cut] == "~"))
                if markers - {cut}:
                    hits.append(i)
        self.assertEqual(row["matching"], hits)
        self.assertEqual(row["expected"], "present" if hits else "absent")
