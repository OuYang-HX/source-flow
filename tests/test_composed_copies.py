"""Synthetic Java brush widths. Parse selections only."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.dataflow import _Budget
from jstring.domain import WorkLimit

FACT = "stable_constraints"
CHAIN = "int a=x+1; long b=a+1L;"


def drawing(body=CHAIN, expr="b-x", param="int x"):
    source = f"class Brush {{ long width({param}) {{ {body} return {expr}; }} }}".encode()
    start = source.rindex(expr.encode())
    return (Inspector({"Brush.java": source}),
            Request("Brush.java", start, start + len(expr), FACT, {"copies": "composed"}),
            source)


def inspect(*args):
    view, ask, _ = drawing(*args)
    result = view.decide(ask)
    assert result.reason == Reason.SOLVED, result.diagnostics
    return result.answer["facts"][FACT]


class ComposedCopies(TestCase):
    def test_promoted_width_at_each_step(self):
        for body, expr, expected in [
            (CHAIN, "b-x", [2-2**32, 2]),
            (CHAIN, "b-a", [1]),
            ("int a=x+1; long b=a-1;", "b-x", [0]),
            ("long a=x+1; long b=a-1;", "b-x", [-2**32, 0]),
            ("long a=1L+x; long b=a-1;", "b-x", [0]),
            ("int a=x-1; long b=a-2L;", "b-x", [-3, 2**32-3]),
            ("int a=x+1; int c=a+1; long b=c+1;", "b-x", [3-2**32, 3]),
            ("int a=x+1; long b=a+1;", "b-a", [1-2**32, 1]),
        ]:
            with self.subTest(body=body, expr=expr):
                self.assertEqual(inspect(body, expr)["values"], expected)
        self.assertEqual(inspect("long a=x+1; long b=a+1;", "b-x", "long x")["values"], [2])

    def test_guard_and_witnesses(self):
        report = inspect(CHAIN + " if(b<x) return 0;")
        self.assertEqual(report["values"], [2])
        self.assertIn("guard", [step["role"] for step in report["evidence"]])
        _, _, source = drawing(CHAIN + " if(b<x) return 0;")
        spans = [step["byteOffset"] for step in report["evidence"] if step["role"] == "stable copy"]
        self.assertEqual([source[s["start"]:s["end"]] for s in spans], [b"x+1", b"a+1L"])
        self.assertEqual(inspect(CHAIN + " if(b>=x) return 0;", "x")["values"], [2**31-1])
        self.assertEqual(inspect(CHAIN + " if(b-1L<x) return 0;")["values"], [2])

    def test_mutation_and_slot_cap(self):
        for body in ("int a=x+1; a++; long b=a+1L;", CHAIN + " x++;",
                     "int a=x+1; int c=a+1; int d=c+1; long b=d+1L;"):
            view, ask, _ = drawing(body)
            self.assertEqual(view.decide(ask).to_dict(), view.decide(replace(ask, contract=None)).to_dict())

    def test_isolation(self):
        for reverse in (False, True):
            view, query, _ = drawing()
            legacy = replace(query, contract=None)
            baseline = drawing()[0].decide(legacy).to_dict()
            batch = [query, legacy] if reverse else [legacy, query]
            results = view.decide_many(batch)
            self.assertEqual(results[batch.index(legacy)].to_dict(), baseline)
            report = results[batch.index(query)].answer["facts"][FACT]
            report["values"].clear()
            report["evidence"].clear()
            fresh = view.decide(query).answer["facts"][FACT]
            self.assertTrue(fresh["evidence"])
            self.assertEqual(fresh["values"], [2-2**32, 2])
            self.assertEqual(view.decide(legacy).to_dict(), baseline)

    def test_closed_contract_and_failures(self):
        view, query, _ = drawing()
        for bad in ({}, {"copies": True}, {"copies": "other"}, {"copies": "composed", "extra": 1}):
            self.assertEqual(view.decide(replace(query, contract=bad)).reason, Reason.INVALID_INPUT)
        for error in (RuntimeError, ValueError):
            with patch.object(_Budget, "spend", side_effect=error("unexpected")):
                with self.assertRaisesRegex(error, "unexpected"):
                    drawing()[0].decide(query)
        with patch.object(_Budget, "spend", side_effect=WorkLimit("stop")):
            self.assertEqual(view.decide(query).reason, Reason.EXHAUSTED)
        self.assertEqual(view.decide(query).reason, Reason.EXHAUSTED)
        self.assertEqual(view.decide(replace(query, contract=None)).reason, Reason.SOLVED)
