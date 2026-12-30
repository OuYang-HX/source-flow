import json
import unittest
from unittest.mock import patch

from evaluation.quality import boolean_cost as cost


class BooleanCostTest(unittest.TestCase):
    def test_null(self):
        x, y = ("input", 0), ("input", 1)
        for op, a, b, expected in (
            ("and", False, None, False), ("and", None, True, None),
            ("or", True, None, True), ("or", False, None, None),
            ("eq", None, None, None), ("ne", None, False, None),
        ):
            self.assertIs(cost.evaluate((op, x, y), (a, b)), expected)
        self.assertIs(cost.evaluate(("is", x, None), (None,)), True)
        self.assertIs(cost.evaluate(("not", x), (None,)), None)
        self.assertEqual(cost.scalar(("constant", None), (True,))["verdict"], "always-null")

    def test_witness_and_influence(self):
        result = cost.scalar(("and", ("input", 0), ("input", 1)), (True, True))
        cost.check(result, dict(verdict="mixed", essential=[0, 1],
                                counts=dict(false=5, true=1, null=3),
                                witnesses=dict(false=[False, False], true=[True, True],
                                               null=[True, None])))
        for (_, flags, expr, _), indices in zip(list(cost.cases())[:3], [[0], [0], []]):
            answer = cost.scalar(expr, flags)
            self.assertEqual(answer["essential"], indices)
            cost.check(cost.solve(expr, flags), answer)

    def test_suite(self):
        def nodes(expr):
            return 1 + sum(nodes(x) for x in expr if isinstance(x, tuple))

        sizes = set()
        for name, flags, expr, batch in cost.cases():
            self.assertLessEqual(nodes(expr), 128)
            sizes.add(cost.spec(name, flags, expr, batch)["rows"])
        self.assertGreaterEqual(len(sizes), 5)
        self.assertTrue({2, 3**10, 2**16} <= sizes)

    def test_replay(self):
        with patch.object(cost, "cases", return_value=[("test", (False,), ("input", 0), 2)]):
            raw = json.loads(json.dumps(cost.measure()))
            samples = raw["cases"][0]["samples"]
            for s in samples:
                s["elapsed_ns"] = 2 * (s["pair"] + 1) * (2 if s["method"] == "scalar" else 1)
            summary = cost.summarize(raw)["cases"]["test"]
            self.assertEqual(summary["ns_per_call"]["bitset"], dict(median=4.5, p95=8))
            self.assertEqual(summary["paired_scalar_over_bitset"]["median"], 2)
            samples[0]["result"]["witnesses"]["true"][0] = 1
            with self.assertRaises(ValueError):
                cost.summarize(raw)
            samples[0]["result"]["witnesses"]["true"][0] = True
            samples.reverse()
            with self.assertRaises(ValueError):
                cost.summarize(raw)
            samples.reverse()
            samples.pop()
            with self.assertRaises(ValueError):
                cost.summarize(raw)
