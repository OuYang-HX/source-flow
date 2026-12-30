"""Public queries for signed Java differences, opt-in budgets and isolation."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, Reason
from jstring.dataflow import _Budget
from jstring.domain import Limit, WorkLimit, alternatives, interval
from jstring.stable_constraints import _intersect

FACT, OLD = "stable_constraints", "inferred_constraints"


def drawing(params, body, result):
    source = f"class Ink {{ long draw({params}) {{ {body} return {result}; }} }}".encode()
    start = source.rindex(result.encode())
    view = Inspector({"Ink.java": source})
    return view, lambda fact=FACT: Request("Ink.java", start, start+len(result), fact)


def inspect(params, body, expr):
    view, ask = drawing(params, body, expr)
    item = view.decide(ask())
    assert item.reason == Reason.SOLVED, item.diagnostics
    return item.answer["facts"][FACT]


class StableConstraints(TestCase):
    def test_wrap_first_widen_later(self):
        for args, body, values in [
            ("int x", "long a=x+1;", [1-2**32, 1]),
            ("int x", "long a=1L+x;", [1]),
            ("int x", "int a=x+1;", [1]),
            ("long x", "long a=x+1;", [1]),
            ("int x", "int b=x-1; long a=b;", [-1, 2**32-1]),
            ("int x", "long a=x+1; if(a>=x) return 0;", [1-2**32]),
            ("int x", "long a=x+1; if(a<x) return 0;", [1]),
            ("byte x", "int a=x+0xff;", [255]),
        ]:
            with self.subTest(body=body, args=args):
                item = inspect(args, body, "a-x")
                self.assertEqual(item["values"], values)
                self.assertEqual(item["interval"], dict(lower=min(values), upper=max(values)))

    def test_guard_conjunction_and_evidence(self):
        item = inspect("byte x, byte y", "int a=x; if (a>y || a<y-1) return 0;", "x-y")
        self.assertEqual(item["values"], [-1, 0])
        self.assertTrue({"parameter", "definition", "guard"} <= {r["role"] for r in item["evidence"]})
        item = inspect("int x, int y", "int a=x; if (x>y || a<y) return 0;", "x-y")
        self.assertEqual(item["values"], [0])

    def test_compatible_branches_only(self):
        result = inspect("int x", "long a=x+1; if(a<x) {} else {}", "a-x")
        self.assertEqual(result["values"], [1-2**32, 1])
        self.assertIn("stable copy", [s["role"] for s in result["evidence"]])
        self.assertEqual(inspect("int x", "int a=x; x++;", "a-x")["values"], [-1])

    def test_restricted_value_set(self):
        datum = alternatives("integer", (-5, 0, 4), frozenset())
        self.assertEqual(_intersect(datum, [(-5, -3), (1, 5)], 32).values, (-5, 4))
        self.assertEqual(_intersect(datum, [(8, 9)], 32), datum)
        wide = interval(-2**31, 2**31-1, frozenset())
        self.assertEqual(_intersect(wide, [(2**31-1, 2**31)], 32).values, (-2**31, 2**31-1))
        self.assertEqual(_intersect(wide, [(-2**40, 2**40)], 32), wide)

    def test_original_answer_and_cache_are_isolated(self):
        view, query = drawing("int x", "long a=x+1;", "a-x")
        old = view.decide(query(OLD))
        fresh = view.decide(query())
        self.assertEqual(old.answer["facts"][OLD]["interval"], dict(lower=1-2**32, upper=2**32-1))
        self.assertNotIn("values", old.answer["facts"][OLD])
        first = fresh.to_dict()
        fresh.answer["facts"][FACT]["values"].clear()
        self.assertEqual(view.decide(query(OLD)).to_dict(), old.to_dict())
        self.assertEqual(view.decide(query()).answer["facts"][FACT]["values"], [1-2**32, 1])
        self.assertEqual(first["reason"], "solved")
        for order in ([query(OLD), query()], [query(), query(OLD)]):
            another, _ = drawing("int x", "long a=x+1;", "a-x")
            self.assertEqual([r.to_dict() for r in another.decide_many(order)],
                             [view.decide(r).to_dict() for r in order])

    def test_context_free_budget_category_survives_a_warm_cache(self):
        for error, status in ((WorkLimit, Reason.EXHAUSTED), (Limit, Reason.INDETERMINATE)):
            with patch.object(_Budget, "spend", side_effect=error("identical diagnostic")):
                view, query = drawing("int x", "long a=x+1;", "a-x")
                self.assertEqual(view.decide(query(OLD)).reason, Reason.INDETERMINATE)
                for _ in range(2):
                    record = view.decide(query())
                    self.assertEqual(record.reason, status)
                    self.assertNotIn("interval", record.answer["facts"][FACT])
                    self.assertEqual(record.diagnostics, ("identical diagnostic",))

    def test_other_grammars_and_unexpected_failures(self):
        q = Request("ink.py", 4, 5, FACT)
        self.assertEqual(Inspector({"ink.py": "x = 5"}).decide(q).reason, Reason.UNSUPPORTED)
        view, query = drawing("int x", "long a=x+1;", "a-x")
        with patch.object(_Budget, "spend", side_effect=RuntimeError("internal")):
            with self.assertRaisesRegex(RuntimeError, "internal"):
                view.decide(query())
