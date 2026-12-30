"""Exact row widths and within-row relations over inert, literal sequences."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.sequence_state import _query

FACT = "sequence_state"


def request(data, *, file="paper.py", point="a[0]"):
    encoded = data.encode()
    start = encoded.rindex(point.encode())
    return Inspector({file: data}), (file, start, start + len(point.encode()), FACT)


def shape(width, rows, *equal):
    return dict(require="row-layout", width=width, rows=rows, equal=[list(p) for p in equal])


def py(*values):
    return request("def draw():\n a=" + str(list(values)) + "\n return a[0]\n")


def reply(view, key, contract):
    decision = view.decide(Request(*key, contract))
    if decision.reason != Reason.SOLVED:
        raise AssertionError(decision.to_dict())
    return decision.answer["facts"][FACT]


class SequenceLayoutTest(unittest.TestCase):
    def test_cardinality_and_equality_are_distinct(self):
        for n in range(1, 13):
            for width in range(1, 5):
                with self.subTest(n=n, width=width):
                    layout = shape(width, 2)
                    fact = reply(*py(*range(n)), layout)
                    actual = fact["layout"]
                    self.assertEqual(actual["completeRows"] * width + actual["trailing"], n)
                    self.assertLess(actual["trailing"], width)
                    self.assertEqual(actual["surplus"] - actual["shortfall"], n - 2 * width)
                    self.assertEqual(min(actual["surplus"], actual["shortfall"]), 0)
                    self.assertEqual(fact["comparison"], "matches" if n == 2 * width else "differs")
                    self.assertEqual(actual["misses"], [])

    def test_partial_rows_are_not_filled(self):
        view, key = py(1, 1, 1, 2, 3, 4, 5, 6)
        fact = reply(view, key, shape(3, 1, (2, 1), (1, 0)))
        self.assertEqual(fact["metric"], "row-layout")
        self.assertEqual(fact["layout"], dict(width=3, rows=1, equal=[[0, 1], [1, 2]],
                         completeRows=2, trailing=2, shortfall=0, surplus=5, misses=[[1, 0, 1], [1, 1, 2]]))
        self.assertEqual(fact["comparison"], "differs")
        empty = reply(view, key, shape(64, 64, (1, 0)))["layout"]
        self.assertEqual((empty["misses"], empty["shortfall"], empty["trailing"]), ([], 4088, 8))

    def test_sql_projection(self):
        sql = "SELECT 7, 7, 2, 9"
        view, key = request(sql + ";", file="paper.sql", point=sql)
        fact = reply(view, key, shape(2, 2, (0, 1)))
        self.assertEqual(fact["layout"]["misses"], [[1, 0, 1]])
        self.assertEqual(fact["comparison"], "differs")
        self.assertEqual(reply(view, key, shape(2, 2))["comparison"], "matches")

    def test_alias_and_copy(self):
        code = "package p\nfunc draw() int {a:=[4]int{3,3,8,8}; b:=a; b[1]=0;return a[0]}\n"
        for go, wanted in ((code, []), (code.replace("[4]int", "[]int"), [[0, 0, 1]])):
            view, key = request(go, file="grid.go")
            fact = reply(view, key, shape(2, 2, (0, 1)))
            self.assertEqual(fact["layout"]["misses"], wanted)
            self.assertEqual(fact["comparison"], "differs" if wanted else "matches")

    def test_shared_solver_independent_layouts(self):
        view, key = py(1, 2, 1, 2)
        spec = shape(2, 2, (0, 1))
        batch = [None, spec, shape(4, 1, (0, 2)), dict(require="length-prefix"), spec, None]
        with patch("jstring.sequence_state._query", wraps=_query) as query:
            rows = [d.answer["facts"][FACT] for d in view.decide_many(Request(*key, x) for x in batch)]
            self.assertEqual(query.call_count, 1)
        self.assertEqual([r["comparison"] for r in rows],
                         ["unrequested", "differs", "matches", "differs", "differs", "unrequested"])
        self.assertNotIn("layout", rows[0])
        self.assertNotIn("layout", rows[3])
        spec["equal"].clear()
        rows[1]["layout"]["equal"][0].clear()
        rows[1]["layout"]["misses"][0].clear()
        self.assertEqual(rows[4], reply(view, key, shape(2, 2, (0, 1))))
        self.assertEqual(reply(view, key, spec)["comparison"], "matches")
        self.assertEqual(rows[0], rows[-1])
        self.assertIsNone(view._resolver)
        self.assertIsNone(view._dataflow)

    def test_incomplete_sources_and_contracts(self):
        good = shape(3, 1, (0, 1))
        view, key = py(1, 1, 0)
        bad = [dict(good, width=i) for i in (True, -1, 0, 65, "3", 0.5)]
        bad += [dict(good, rows=i) for i in (None, 0, False, 65, "1")]
        bad += [dict(good, equal=p) for p in (None, (), [[0, 2], [2, 0]], [[0, 3]],
                [[0, 1, 2]], [[0]], [[1, 1]], [[1, True]], [[-1, 1]], [1, 2], [[0, 1]] * 33)]
        bad += [dict(good, other=1), dict(good, marker=0), dict(good, require="other"),
                {k: v for k, v in good.items() if k != "equal"}]
        self.assertEqual([r.reason for r in view.decide_many(Request(*key, c) for c in bad)],
                         [Reason.INVALID_INPUT] * len(bad))
        view, key = request("def f():\n a=[1,2,3]\n a[1]=fill()\n return a[0]\n")
        result = view.decide(Request(*key, good))
        self.assertEqual(result.reason, Reason.UNSUPPORTED)
        incomplete = result.answer["facts"][FACT]
        self.assertEqual(incomplete["comparison"], "unknown")
        self.assertNotIn("layout", incomplete)
