"""Check the exercise data contract without loading any exercise as code."""

from collections import Counter, defaultdict
import hashlib
import json
import re
import unittest

from evaluation.quality.surround_cases import cases, registration


class SurroundCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 264)
        self.assertEqual([r["id"] for r in rows], sorted({r["id"] for r in rows}))
        languages = "java javascript typescript tsx arkts python go rust c cpp sql".split()
        counts = Counter()
        families = defaultdict(set)
        for row in rows:
            self.assertEqual(set(row), {
                "id", "language", "file", "before", "after",
                "expected", "family", "split", "group",
            })
            if row["language"] == "arkts":
                self.assertTrue(row["file"].endswith(".ets"))
            families[row["split"]].add(row["family"])
            counts[row["language"], row["split"], row["group"], row["expected"]] += 1
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))
        for language in languages:
            for split in ("calibration", "heldout"):
                for expected in ("changed", "equal"):
                    self.assertEqual(counts[language, split, "regular", expected], 4)
                self.assertEqual(counts[language, split, "protection", "unpaired"], 4)

    def _selection(self, side):
        self.assertEqual(set(side), {"source", "start", "end", "value"})
        data = side["source"].encode("utf-8")
        start, end = side["start"], side["end"]
        self.assertTrue(0 < start < end < len(data))
        prefix = data[:start].decode("utf-8")
        self.assertLess(len(prefix), start)
        expr = data[start:end].decode("ascii")
        self.assertRegex(expr, r"^[0-9 ()+-]+$")
        self.assertRegex(expr, r"[+-]")
        # Accumulate signed literals with the enclosing parentheses' signs.
        signs, sign, total = [1], 1, 0
        for token in re.findall(r"[0-9]+|[()+-]", expr):
            if token == "(":
                signs.append(signs[-1] * sign)
                sign = 1
            elif token == ")":
                self.assertGreater(len(signs), 1)
                signs.pop()
            elif token in ("+", "-"):
                sign = 1 if token == "+" else -1
            else:
                self.assertTrue(0 <= int(token) <= 200)
                total += signs[-1] * sign * int(token)
        self.assertEqual(signs, [1])
        self.assertEqual(total, side["value"])
        return expr, (prefix, data[end:].decode("utf-8"))

    def test_byte_ranges_and_labels(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                a, left = self._selection(row["before"])
                b, right = self._selection(row["after"])
                self.assertNotEqual(a, b)
                if row["group"] == "regular":
                    self.assertEqual(left, right)
                    same = row["before"]["value"] == row["after"]["value"]
                    self.assertEqual(row["expected"], "equal" if same else "changed")
                else:
                    self.assertNotEqual(left, right)
                    if row["language"] == "sql":
                        self.assertNotEqual(left[1], right[1])
                    else:
                        self.assertIn("leafCount(", left[0])
                        self.assertIn("waveCount(", right[0])
                    self.assertEqual(row["expected"], "unpaired")

    def test_registration(self):
        def digest(data):
            raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            return hashlib.sha256(raw.encode("utf-8") + b"\n").hexdigest()

        rows = cases()
        complete = digest(rows)
        labels = [
            dict(id=r["id"], expected=r.pop("expected"),
                 before=r["before"].pop("value"), after=r["after"].pop("value"))
            for r in rows
        ]
        self.assertEqual(registration(), {
            "cases": complete, "inputs": digest(rows), "labels": digest(labels),
        })
