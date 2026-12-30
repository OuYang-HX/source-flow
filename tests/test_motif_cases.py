import hashlib
import json
import re
import unittest
from collections import Counter

from evaluation.quality.motif_cases import cases, registration


class MotifCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        ids = [row["id"] for row in rows]
        self.assertEqual(ids, sorted(set(ids)))
        extensions = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
                          arkts="ets", python="py", go="go", rust="rs", c="c", cpp="cpp")
        self.assertEqual(len(rows), 300)
        for language, ext in extensions.items():
            for split, family in (("calibration", "line"), ("heldout", "edge-arc")):
                block = [r for r in rows if r["language"] == language and r["split"] == split]
                self.assertEqual({r["family"] for r in block}, {family})
                self.assertEqual({r["file"] for r in block}, {"Motif." + ext})
                self.assertEqual(len({r["source"] for r in block}), 15)
                self.assertEqual(Counter(r["expected"] for r in block), {
                    "literal-only": 4, "parameter-component": 4, "mixed": 4, "unknown": 3})

    def test_selection_and_labels(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                source = row["source"]
                self.assertTrue(source.isascii())
                self.assertNotRegex(source, r"[@~]")
                self.assertEqual(source.count("mark("), 2)
                start, end = row["start"], row["end"]
                self.assertEqual(start, source.rindex("mark(") + 5)
                self.assertEqual(end, source.index("\n", start) - (1 if row["language"] in
                                 {"go", "python"} else 2))
                self.assertEqual(source[end], ")")
                if "tones[" in source or "step = step - 1" in source:
                    self.assertEqual(source[start:end], "ink")
                    self.assertEqual(row["group"], "protection")
                    self.assertEqual(row["expected"], "unknown")
                    self.assertIsNone(row["leaves"])
                    continue
                self.assertEqual(row["group"], "regular")
                draw = source[source.index("draw("):]
                calls = re.findall(r"(?:line|edge|arc)\(([^()]*)\)", draw)
                self.assertEqual(len(calls), 2)
                left, right = [call.split(", ") for call in calls]
                if row["split"] == "calibration":
                    self.assertIn("stamp(offset, x, y)", source)
                    paths = [left[1:], right[1:]]
                else:
                    self.assertIn("stamp(y, z, x)", source)
                    self.assertIn("stamp(z, x, offset)", source)
                    paths = [[left[0], left[2]], right[:2]]
                count = sum(any(arg.isalpha() for arg in path) for path in paths)
                self.assertEqual(row["expected"], ("literal-only", "mixed",
                                                   "parameter-component")[count])
                spans = [list(m.span()) for m in re.finditer(r"\b[0-9]+\b", source)
                         if m.group() != "88"]
                for name in {"width", "height"}:
                    if any(name in path for path in paths):
                        pos = source.index(name)
                        spans.append([pos, pos + len(name)])
                self.assertEqual(row["leaves"], sorted(spans))

    def test_registration(self):
        rows = cases()
        result = registration()
        self.assertEqual(result["count"], len(rows))
        for key, fields in [
            ("inputs_sha256", "id language file source start end split family"),
            ("labels_sha256", "id group expected leaves"),
        ]:
            projection = [{k: row[k] for k in fields.split()} for row in rows]
            data = json.dumps(projection, sort_keys=True, separators=(",", ":"))
            self.assertEqual(result[key], hashlib.sha256(data.encode() + b"\n").hexdigest())
