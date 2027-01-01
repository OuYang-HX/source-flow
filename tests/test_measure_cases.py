import math
import re
import unittest
from collections import Counter, defaultdict

from evaluation.quality.measure_cases import cases


class MeasureCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 352)
        self.assertEqual([r["id"] for r in rows], sorted({r["id"] for r in rows}))
        extensions = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
                          arkts="ets", python="py", go="go", rust="rs", c="c", cpp="cpp", sql="sql")
        groups = defaultdict(list)
        families = defaultdict(set)
        for row in rows:
            self.assertEqual(row["file"], "Sketch." + extensions[row["language"]])
            groups[row["language"], row["metric"], row["split"]].append(row)
            families[row["split"]].add(row["family"])
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))
        for language in extensions:
            sources = set()
            for metric in ("cyclomatic", "halstead-volume"):
                for split in ("calibration", "heldout"):
                    block = groups[language, metric, split]
                    sources.update(r["source"] for r in block)
                    self.assertEqual(Counter((r["group"], r["expected"]) for r in block), {
                        ("regular", "over-limit"): 3, ("regular", "within-limit"): 3,
                        ("protection", "unknown"): 2})
            self.assertEqual(len(sources), 32)

    def test_spans_and_counts(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                source = row["source"].encode()
                start, end = row["start"], row["end"]
                self.assertTrue(0 <= start < end <= len(source))
                before, selected, after = (s.decode() for s in
                                           (source[:start], source[start:end], source[end:]))
                self.assertNotIn("~", row["source"])
                sql = row["language"] == "sql"
                branch = row["metric"] == "cyclomatic"
                self.assertEqual(row["maximum"], 4 if branch else 20)
                if sql:
                    self.assertEqual(before, "SELECT ")
                    self.assertTrue(after.startswith(" AS pixels FROM "))
                    if branch:
                        self.assertRegex(selected, r"(?s)^CASE\b.*\bEND$")
                elif branch:
                    self.assertRegex(selected, r"^[^\n]*shade(Width|Height)\(")
                    self.assertTrue(selected.endswith("9" if row["language"] == "python" else "}"))
                    self.assertEqual(after.strip(), "}" if row["language"] == "java" else "")
                else:
                    self.assertTrue(before.endswith("return "))
                    self.assertRegex(after, r"^;?\n")
                if row["group"] == "protection":
                    self.assertIsNone(row["counts"])
                    self.assertRegex(selected, (r"CASE (span|rise)|SELECT|goto|switch|match|try|"
                                                r"def shade|shade =|shade :=|IntSupplier") if branch else
                                     r"stroke\(|inks\[|ABS\(|SELECT")
                    continue
                if branch:
                    d = len(re.findall(r"\bWHEN\b" if sql else r"\bif\b", selected))
                    value = 1 + d
                    self.assertEqual(row["counts"], dict(decisions=d, complexity=value))
                else:
                    ops = re.findall(r"[-+*]", selected)
                    args = re.findall(r"\w+", selected)
                    self.assertRegex(selected, r"^(?:span|rise|[0-9 ()+*-])+$")
                    self.assertEqual(len(args), len(ops) + 1)
                    length = len(ops) + len(args)
                    vocabulary = len(set(ops + args))
                    self.assertEqual(row["counts"], dict(
                        operators=len(ops), operands=len(args), distinctOperators=len(set(ops)),
                        distinctOperands=len(set(args)), length=length, vocabulary=vocabulary))
                    value = math.log2(vocabulary ** length)
                self.assertEqual(row["expected"], "over-limit" if value > row["maximum"]
                                 else "within-limit")
