"""Parse classroom arithmetic only. No Java code is run."""
from types import SimpleNamespace
from unittest import TestCase

from tree_sitter import Parser

from jstring.bindings import Bindings
from jstring.conversions import _JAVA
from jstring.dataflow import _Budget
from jstring.difference_bounds import GuardFrame, difference, refine
from jstring.domain import interval
from jstring.languages import grammar
from jstring.predicates import declared


def classroom(body, params="int x, int y"):
    source = f"class Lesson {{ long score({params}) {{ {body} }} }}"
    root = Parser(grammar("java")).parse(source.encode()).root_node
    assert not root.has_error
    method = root.named_child(0).child_by_field_name("body").named_child(0)
    names = Bindings(method, "java")
    storage = {d: declared(d, "java", storage=True) for d, *_ in names.references()}
    flow = SimpleNamespace(ir=SimpleNamespace(bindings=names), storage=storage,
                           budget=_Budget(), cycles=set(), stable_copies=True)
    frame = GuardFrame()
    for slot, token in storage.items():
        if typ := _JAVA.get(token):
            frame.env[slot] = interval(typ.lower, typ.upper, frozenset())
    block = method.child_by_field_name("body")
    guards = [n.child_by_field_name("condition") for n in block.named_children
              if n.type == "if_statement"]
    sub = block.named_children[-1].named_child(0)
    return flow, frame, guards, (sub.child_by_field_name("left"), sub.child_by_field_name("right"))


class StableProjection(TestCase):
    def test_explicit_opt_in(self):
        flow, f, _, pair = classroom("int a=x; long b=a; return b-x;")
        del flow.stable_copies
        self.assertIsNone(difference(flow, f, *pair))
        self.assertEqual(flow.budget.remaining, 32768)
        flow.stable_copies = True
        self.assertEqual(difference(flow, f, *pair), (0, 0))
        self.assertFalse(f.copy_guards)

    def test_assignment_after_promotion(self):
        for params, expression, expected in [
            ("int x", "x+1", (1-2**32, 1)), ("int x", "1L+x", (1, 1)),
            ("char x", "x-1", (-1, -1)), ("byte x", "x+127", (127, 127)),
            ("long x", "x-1", (-1, 2**64-1)),
        ]:
            flow, f, _, pair = classroom(f"long a={expression}; long b=a; return b-x;", params)
            self.assertEqual(difference(flow, f, *pair), expected)

    def test_overflow_edge_and_join(self):
        flow, f, (guard,), pair = classroom("long a=x+1; if(a<x) {} return a-x;")
        other = f.copy()
        self.assertTrue(refine(flow, f, guard, True))
        self.assertTrue(refine(flow, other, guard, False))
        self.assertEqual(difference(flow, f, *pair), (1-2**32,)*2)
        self.assertEqual(difference(flow, other, *pair), (1, 1))
        self.assertEqual(difference(flow, f.merged(other), *pair), (1-2**32, 1))
        self.assertFalse(f.merged(other, widen=True).copy_guards)

    def test_both_kinds_of_guard(self):
        flow, f, (guard,), pair = classroom("int a=x; if(x<=y && a>=y) {} return x-y;")
        self.assertTrue(refine(flow, f, guard, True))
        self.assertTrue(f.guards_int and f.copy_guards)
        self.assertEqual(difference(flow, f, *pair), (0, 0))

    def test_reject(self):
        for text in ["int a=x; x++;", "int a=x; a+=1;", "int a; if(x>0) a=x;",
                     "{ int a=x; }", "int b=x+1; long a=b-1;",
                     "short b=(short)x; byte a=(byte)b;", "short a=x;"]:
            with self.subTest(text=text):
                flow, f, _, pair = classroom(text+" return a-x;")
                self.assertIsNone(difference(flow, f, *pair))
        flow, f, _, pair = classroom("int a=x; long b=a; return b-x;")
        flow.cycles = {1}
        self.assertIsNone(difference(flow, f, *pair))
        flow.cycles.clear()
        other = f.copy()
        del other.env[next(s for s in f.env if s.text == b"a")]
        self.assertIsNone(difference(flow, f.merged(other), *pair))

    def test_no_second_offset(self):
        flow, f, (guard,), _ = classroom("long a=x+1; if(a+2<y) {} return x-y;")
        self.assertTrue(refine(flow, f, guard, True))
        self.assertFalse(f.guards_int or f.copy_guards)

    def test_room_for_parameter_guards(self):
        flow, f, (guard,), pair = classroom(
            "int a=x; if(a<z && x<=y && y<=t && t<=z) {} return x-z;",
            "int x, int y, int t, int z")
        self.assertTrue(refine(flow, f, guard, True))
        self.assertEqual(len(f.guards_int), 3)
        self.assertEqual(difference(flow, f, *pair)[1], 0)

    def test_char_lower_bound_and_guard_direction(self):
        flow, f, (guard,), pair = classroom(
            "int a=x-1; if(a<0) {} return a-x;", "char x")
        self.assertTrue(refine(flow, f, guard, True))
        self.assertEqual(f.env[flow.ir.bindings.declaration(pair[1])].values, (0,))
        self.assertEqual(difference(flow, f, *pair), (-1, -1))

    def test_budget_fallback(self):
        flow, f, _, pair = classroom("int a=x; return a-x;")
        flow.budget.remaining = 10
        self.assertIsNone(difference(flow, f, *pair))
        self.assertGreater(flow.budget.remaining, 0)

    def test_initializer_must_dominate_every_read(self):
        for body in [
            "int a; if(y>0) a=x; else a=x; return a-x;",
            "if(y>0) { int a=x; } return a-x;",
            "int a=b; int b=x; return a-x;",
            "int a=x; int b=a; if(y>0) x=3; return b-x;",
            "int a=x; int b=a; if(y>0) a++; return b-x;",
        ]:
            with self.subTest(body=body):
                flow, f, _, pair = classroom(body)
                self.assertIsNone(difference(flow, f, *pair))
