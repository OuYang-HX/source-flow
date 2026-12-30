import unittest
from itertools import product
from math import comb

from jstring.nest_counts import coefficients, evaluate

N = ("input", 0, False)
I = ("index", 0, False)


def enumerate_visits(bounds, n, indices=()):
    if len(indices) == len(bounds):
        return 1
    kind, x, inclusive = bounds[len(indices)]
    stop = n if kind == "input" else x if kind == "constant" else indices[x]
    return sum(enumerate_visits(bounds, n, indices + (k,))
               for k in range(stop + inclusive))


class NestCounts(unittest.TestCase):
    def test_examples(self):
        for bounds, expected in [
            ((N,), (0, 1)),
            ((N, I), (0, 0, 1)),
            ((N, ("index", 0, True)), (0, 1, 1)),
            ((N, N), (0, 1, 2)),
            ((N, I, I), (0, 0, 1, 2)),
            ((N, ("constant", 4, True), I), (0, 0, 5)),
            ((("constant", 0, False), N, I), (0,)),
        ]:
            self.assertEqual(coefficients(bounds), expected)

    def test_small(self):
        for parents in [(N, N, I, ("index", 1, False), I, ("index", 2, False)),
                        (("constant", 2, False), I, N, ("index", 1, False)),
                        (N, I, ("index", 1, False), ("index", 2, False))]:
            for flags in product((False, True), repeat=len(parents)):
                bounds = tuple((k, x, flag) for (k, x, _), flag in zip(parents, flags))
                poly = coefficients(bounds)
                for n in range(5):
                    self.assertEqual(evaluate(poly, n), enumerate_visits(bounds, n),
                                     (bounds, n))

    def test_large(self):
        n = 1_000_000
        for root in (("constant", n, True), ("input", 0, True)):
            self.assertEqual(evaluate(coefficients((root,) * 6), n), (n + 1)**6)
            chain = (root,) + tuple(("index", i, True) for i in range(5))
            self.assertEqual(evaluate(coefficients(chain), n), comb(n + 6, 6))

    def test_invalid(self):
        for bounds in [(), [N], (N,) * 7, (I,), (N, ("index", 1, True)),
                       (N, ("index", -1, False)), (("input", 1, False),),
                       (("constant", -1, True),), (("constant", 1000001, False),),
                       (("input", False, True),), (("input", 0, 1),),
                       (("bad", 0, True),), (list(N),), ((),)]:
            with self.assertRaises(ValueError):
                coefficients(bounds)
        for poly, n in [((1,), False), ((1,), -1), ((1,), 1000001), ((1,), 1.0),
                        ((True,), 0), ((), 1), ([1], 0), ((1,) * 8, 1)]:
            with self.assertRaises(ValueError):
                evaluate(poly, n)
