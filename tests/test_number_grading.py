"""Synthetic color arithmetic only."""
import os
import unittest

from evaluation.quality.number_grading import grade, locate


def answer(value):
    if value is None:
        return dict(complete=False, value=None, reasons=["unknown paint"], operations=[], evidence=[])
    site = dict(byteOffset=dict(start=0, end=5))
    op = dict(site=site, operator="|", operands=[dict(converted=value), dict(converted=0)],
              effectiveCount=None, value=value)
    return dict(complete=True, value=value, reasons=[], operations=[op], evidence=[site])


class NumberGrading(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("AST_GREP"), "requires an explicit ast-grep executable")
    def test_nested_bytes(self):
        data = "/*色*/\r\nconst 蓝 = (~3 | 4) +\r\n 2;".encode()
        sources = {"画/color.js": data, "b/color.js": b"ink / 2", "blank.js": b""}
        spans = locate(sources, os.environ["AST_GREP"])
        self.assertEqual(spans, {"画/color.js": [(data.index(b"("), data.index(b";")),
                                                (data.index(b"~"), data.index(b"3") + 1),
                                                (data.index(b"~"), data.index(b"4") + 1)],
                                 "b/color.js": [(0, 7)], "blank.js": []})

    def test_paths(self):
        for bad in ("../ink.js", "/ink.js", "a//b", "C:/art", "a\\b", "./art"):
            with self.assertRaises(ValueError):
                locate({bad: b""}, "unused")

    def setUp(self):
        self.labels = [dict(file="ink.js", start=i, end=i + 5, expected=3,
                            split="held" if i else "calibration") for i in range(0, 30, 6)]
        self.points = {"ink.js": [(i, i + 5) for i in (0, 6, 12, 18, 30)]}
        self.old = {("ink.js", i, i + 5): answer(v) for i, v in enumerate_values([3, 3, 2, None])}
        self.new = {("ink.js", i, i + 5): answer(v) for i, v in enumerate_values([None, 2, 3, 3])}

    def test_pairs(self):
        result = grade(self.labels, self.points, self.old, self.new)
        counts = dict(exact=2, wrong=1, unresolved=1, unlocated=1)
        self.assertEqual(result["totals"], dict(cases=5, before=counts, after=counts,
                         regressions=2, newly_exact=2, new_wrong=1, cleared_wrong=1, wrong_delta=0))
        self.assertEqual(result["groups"]["held"]["regressions"], 1)
        self.assertEqual(result["groups"]["calibration"]["after"]["unresolved"], 1)

    def test_bad_answers(self):
        key = ("ink.js", 0, 5)
        for patch in (dict(value=True), dict(complete=1), dict(reasons=["uncertain"]),
                      dict(operations=[]), dict(operations=[{}]), dict(evidence=[]), dict(complete=False)):
            with self.assertRaises(ValueError):
                grade(self.labels, self.points, self.old, {**self.new, key: {**answer(3), **patch}})
        for bad in ({}, {**self.old, ("ink.js", 30, 35): answer(3)},
                    {**self.old, ("ink.js", 24, 29): answer(None)},
                    {("ink.js", False, 5): answer(3), **self.old}):
            with self.assertRaises(ValueError):
                grade(self.labels, self.points, bad, self.new)

    def test_bad_inputs(self):
        for cases in (self.labels * 2, [{}], [dict(self.labels[0], expected=False)] + self.labels[1:]):
            with self.assertRaises(ValueError):
                grade(cases, self.points, self.old, self.new)
        self.points["ink.js"].append((0, 5))
        with self.assertRaises(ValueError):
            grade(self.labels, self.points, self.old, self.new)


def enumerate_values(values):
    return ((6 * i, v) for i, v in enumerate(values))


if __name__ == "__main__":
    unittest.main()
