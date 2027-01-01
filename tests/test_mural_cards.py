"""Independent finite-grid checks for the hand-labelled mural exercises."""

import ast
from collections import Counter
from itertools import product
import unittest

from evaluation.quality.mural_cards import cards


_ARITY = {"stamp": 4, "fit": 3, "mirror": 3, "quota": 2}


def _value(node, x, y):
    if isinstance(node, ast.Name):
        return {"x": x, "y": y}[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int and node.value >= 0:
        return node.value
    if isinstance(node, ast.BinOp):
        left = _value(node.left, x, y)
        right = _value(node.right, x, y)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult) and isinstance(node.left, ast.Constant):
            return left * right
    raise AssertionError(ast.dump(node))


class MuralCardsTest(unittest.TestCase):
    def test_inventory(self):
        rows = cards()
        self.assertEqual(len(rows), 40)
        for key in ("family", "args"):
            self.assertEqual(len({row[key] for row in rows}), 40)
        correlated = 0
        for row in rows:
            args = row["args"]
            self.assertIsInstance(args, tuple)
            self.assertEqual(len(args), _ARITY[row["model"]])
            self.assertTrue(all(isinstance(arg, str) for arg in args))
            correlated += any(sum(name in expr for expr in args) >= 2 for name in ("x", "y"))
        self.assertGreaterEqual(correlated, 20)
        for model, split in product(_ARITY, ("calibration", "heldout")):
            labels = [row["margins"] for row in rows
                      if (row["model"], row["split"]) == (model, split)]
            counts = Counter(None if m is None else min(m) < 0 for m in labels)
            self.assertEqual(counts, {True: 2, False: 2, None: 1})
            self.assertTrue(any(m and min(m) == 0 for m in labels))

    def test_grid(self):
        for row in cards():
            with self.subTest(card=row["family"]):
                if row["margins"] is None:
                    self.assertTrue(any("x * y" in a or "x / y" in a for a in row["args"]))
                    continue
                exprs = [ast.parse(arg, mode="eval").body for arg in row["args"]]
                values = []
                for x, y in product(range(1, 5), repeat=2):
                    args = [_value(expr, x, y) for expr in exprs]
                    model = row["model"]
                    if model == "stamp":
                        a, b, c, d = args
                        self.assertGreaterEqual(b, 1)
                        self.assertGreaterEqual(d, c)
                        values.append((a - c, b - 1, d - (a + b)))
                        continue
                    self.assertGreaterEqual(min(args), 0)
                    if model == "fit":
                        a, b, c = args
                        values.append((c - (a + b),))
                    elif model == "mirror":
                        a, b, c = args
                        values.append((b - (a + a + c),))
                    else:
                        a, b = args
                        values.append((16 - (a + a + a + b),))
                self.assertEqual(tuple(map(min, zip(*values))), row["margins"])
                if row["model"] == "quota":
                    self.assertGreater(len(set(values)), 1)
