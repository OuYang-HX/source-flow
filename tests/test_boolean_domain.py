"""Compare the packed solver with a scalar, exhaustive specification."""
from itertools import product
import unittest

from jstring.boolean_domain import solve


def _scalar(expr, row):
    op, arg = expr[:2]
    if op == "input":
        return row[arg]
    if op == "constant":
        return arg
    left = _scalar(arg, row)
    if op == "not":
        return None if left is None else not left
    if op == "is":
        return left is expr[2]
    right = _scalar(expr[2], row)
    if op == "and" and False in (left, right):
        return False
    if op == "or" and True in (left, right):
        return True
    if None in (left, right):
        return None
    return {"and": True, "or": False, "eq": left == right, "ne": left != right}[op]


def _reference(expr, nullable):
    axes = [(False, True, None) if flag else (False, True) for flag in nullable]
    table = {row: _scalar(expr, row) for row in product(*axes)}
    names = {True: "true", False: "false", None: "null"}
    counts = dict.fromkeys(names.values(), 0)
    witnesses = dict.fromkeys(names.values())
    for row, value in table.items():
        key = names[value]
        counts[key] += 1
        if witnesses[key] is None:
            witnesses[key] = list(row)
    essential = []
    for i in range(len(axes)):
        if any(table[row[:i] + (False,) + row[i+1:]] is not value
               for row, value in table.items()):
            essential.append(i)
    values = set(table.values())
    verdict = "always-" + names[values.pop()] if len(values) == 1 else "mixed"
    return dict(verdict=verdict, counts=counts, witnesses=witnesses, essential=essential)


class BooleanDomainTest(unittest.TestCase):
    def test_scalar_agreement(self):
        x, y, z = (("input", i) for i in range(3))
        for nullable in product((False, True), repeat=3):
            for op in ("and", "or", "eq", "ne"):
                pair = (op, x, ("not", y))
                for target in (False, True, None):
                    for expr in (pair, ("is", pair, target), (op, pair, ("constant", target)),
                                 ("or", ("is", pair, target), ("ne", z, x)),
                                 ("constant", target)):
                        self.assertEqual(solve(expr, nullable), _reference(expr, nullable))

    def test_full_product(self):
        expr = ("ne", ("input", 0), ("input", 15))
        flags = (False,) * 16
        self.assertEqual(solve(expr, flags), _reference(expr, flags))

    def test_bounds(self):
        x = ("input", 0)
        for flags in ((), [False], (1,), (False,) * 17, (True,) * 11, (True,) + (False,) * 15):
            with self.assertRaises(ValueError):
                solve(x, flags)
        for expr in (None, (), list(x), ("input", True), ("input", -1), ("input", 1),
                     ("constant", 1), ("is", x, 0), ("xor", x, x), ("not", x, x), ("or", x)):
            with self.assertRaises(ValueError):
                solve(expr, (True,))
        deep = wide = x
        for _ in range(255):
            deep = ("not", deep)
        self.assertEqual(solve(deep, (True,))["witnesses"]["true"], [False])
        with self.assertRaises(ValueError):
            solve(("not", ("not", deep)), (True,))
        for _ in range(8):
            wide = ("or", wide, wide)
        self.assertEqual(solve(("not", wide), (True,)), solve(deep, (True,)))
        with self.assertRaises(ValueError):
            solve(("or", wide, x), (True,))
