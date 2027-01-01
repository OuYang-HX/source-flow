"""Check the printed assignments and manually labelled rows without executing source."""
from collections import Counter
from itertools import product
import re
import unittest

from evaluation.quality.framing_cases import cases


def malformed(model, text):
    if model == "leader":
        return re.match(r"^@(?!@)", text) is None
    if model == "escape":
        assert "'" not in text
        return (len(text) - len(text.rstrip("^"))) % 2 == 1
    # Replace escaped pairs with inert text before removing complete quoted regions.
    plain = re.sub(r"\^.", "_", text)
    assert "^" not in plain
    if model == "quote":
        return plain.count("'") % 2 == 1
    plain = re.sub(r"'[^']*'", "", plain)
    assert model == "balance" and "'" not in plain
    brackets = re.sub(r"[^\[\]]", "", plain)
    while "[]" in brackets:
        brackets = brackets.replace("[]", "")
    return bool(brackets)


class FramingCases(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 336)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), len(rows))
        buckets = product("java python javascript typescript tsx arkts go".split(),
                          ("leader", "quote", "escape", "balance"),
                          ("calibration", "heldout"), ("present", "absent", "unknown"))
        counts = Counter((r["language"], r["model"], r["split"], r["expected"]) for r in rows)
        self.assertEqual(counts, {bucket: 2 for bucket in buckets})

    def test_rendered_rows(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                source = row["source"]
                data = source.encode()
                call = data[row["start"]:row["end"]].decode()
                arg = data[row["argStart"]:row["argEnd"]].decode()
                self.assertEqual(source.count("draw("), 1)
                self.assertIn(arg, ("x", "left + right"))
                self.assertEqual(call, f"draw({arg})")
                self.assertEqual(row["argStart"], row["start"] + 5)
                self.assertEqual(row["argEnd"], row["end"] - 1)
                if arg == "x":
                    self.assertRegex(source, r"\bx(?:: string)? :?= (?:remote\(left \+ right\)|left \+ right)")
                night, day = re.split(r'\bif (?:day|\(day\))', source)
                pattern = r'(left|right)(?:: string)? :?= (?:remote\()?"([^"]*)"'
                paths = []
                for part in (night, day):
                    assignments = re.findall(pattern, part)
                    self.assertEqual(len(assignments), 2)
                    values = dict(assignments)
                    paths.append(values["left"] + values["right"])
                model = row["model"]
                actual = row["group"], row["expected"], row["matching"]
                if "remote(" in source:
                    self.assertEqual(actual, ("protection", "unknown", None))
                    suffix = values["right"] if 'left = remote(' in day else ""
                    # Two possible external answers must be able to change the verdict.
                    answers = {"leader": ("", "@", "a"), "escape": ("", "^"),
                               "quote": ("", "'"), "balance": ("", "[", "]")}[model]
                    self.assertEqual({malformed(model, a + suffix) for a in answers}, {False, True})
                    continue
                matches = [i for i, value in enumerate(paths) if malformed(model, value)]
                self.assertNotIn(0, matches)
                self.assertEqual(actual, ("regular", "present" if matches else "absent", matches))
