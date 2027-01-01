"""Independent enumeration of the sixteen coordinate pairs per ordinary card."""

import ast
import operator
from collections import Counter
from itertools import product
from unittest import TestCase

from evaluation.quality.stripe_cards import cards


_RULES = {
    "sample": lambda a, b, c: (a - b, c - a - 1),
    "past": lambda a, b: (b - a - 1,),
    "before": lambda a, b, c: (a + b - c,),
    "under": lambda a, b: (a - b,),
}
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}


def _value(node, x, y):
    if isinstance(node, ast.Name):
        return {"x": x, "y": y}[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int and node.value >= 0:
        return node.value
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Mult) and not any(
                isinstance(term, ast.Constant) for term in (node.left, node.right)):
            raise AssertionError("nonconstant factor")
        return _OPS[type(node.op)](_value(node.left, x, y), _value(node.right, x, y))
    raise AssertionError(ast.dump(node))


class StripeCardsTest(TestCase):
    def test_inventory(self):
        rows = cards()
        self.assertEqual(len(rows), 40)
        for field in ("family", "args"):
            self.assertEqual(len({row[field] for row in rows}), 40)
        for model, split in product(_RULES, ("calibration", "heldout")):
            part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            labels = Counter(None if r["margins"] is None else min(r["margins"]) < 0 for r in part)
            self.assertEqual(labels, {True: 2, False: 2, None: 1})
            self.assertTrue(any(r["margins"] and min(r["margins"]) == 0 for r in part))
        correlated = sum(any(sum(name in expr for expr in row["args"]) > 1 for name in "xy")
                         for row in rows if row["margins"] is not None)
        self.assertGreaterEqual(correlated, 20)

    def test_minima(self):
        for row in cards():
            with self.subTest(drawing=row["family"]):
                args = row["args"]
                self.assertIsInstance(args, tuple)
                self.assertEqual(len(args), 3 if row["model"] in ("sample", "before") else 2)
                if row["margins"] is None:
                    self.assertTrue({"x * y", "x / y"}.intersection(args))
                    continue
                expressions = [ast.parse(arg, mode="eval").body for arg in args]
                rule = _RULES[row["model"]]
                values = [rule(*(_value(node, x, y) for node in expressions))
                          for x, y in product(range(1, 5), repeat=2)]
                self.assertEqual(row["margins"], tuple(map(min, zip(*values))))
