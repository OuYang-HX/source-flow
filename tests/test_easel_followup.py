import unittest

from evaluation.quality import easel_followup as supplement


class IndependentOperandCheck(unittest.TestCase):
    def test_complete_selection_through_two_parent_edges(self):
        source = ("# 纸\n"
                  "def paint(p):\n    stamp(p + 5)\n"
                  "def board(q):\n    paint(q)\n    paint(9)\n")
        data = source.encode()
        first = data.index(b"p + 5")
        five = data.index(b"5")
        q = data.index(b"q")
        nine = data.index(b"9")
        self.assertEqual(supplement.argument("python", source, first, five + 1),
                         dict(expected="mixed", leaves=[[five, five + 1], [q, q + 1], [nine, nine + 1]]))
        self.assertIsNone(supplement.argument("python", source, first, first + 1))

    def test_recursive_program_has_no_conclusion(self):
        source = "def fill(m):\n    log(m)\n    fill(m)\n"
        p = source.index("log(") + 4
        self.assertIsNone(supplement.argument("python", source, p, p + 1))

    def test_aliased_and_plain_projections(self):
        cases = [dict(id="one", language="sql", before=dict(source="SELECT 4+7 AS color;"),
                      after=dict(source="SELECT 5+8;"))]
        self.assertEqual(supplement.sql_points(cases), {"onebefore": [[7, 10]], "oneafter": [[7, 10]]})
        baseline = supplement.probe.rules("surround")
        corrected = supplement.selector()
        self.assertEqual(baseline.pop("expression-sql"), "term")
        self.assertEqual(corrected.pop("binary-sql"), "binary_expression")
        self.assertEqual(corrected, baseline)
