"""Concrete witnesses for optional Java copy bounds. Only parse the snippets."""
import operator
import unittest
from types import SimpleNamespace

from tree_sitter import Parser

from jstring.bindings import Bindings
from jstring.dataflow import _Budget
from jstring.difference_bounds import GuardFrame, difference, refine
from jstring.domain import interval
from jstring.languages import grammar
from jstring.predicates import declared
from jstring.stable_copies import stable_copy


I, L = 2**31, 2**63
RANGES = {"byte": (-128, 127), "short": (-32768, 32767), "char": (0, 65535),
          "int": (-I, I-1), "long": (-L, L-1)}


def signed(value, bits):
    half = 2**(bits-1)
    return (value + half) % (2*half) - half


def example(kind, body):
    source = f"class Lesson {{ void compare({kind} x) {{ {body} }} }}"
    root = Parser(grammar("java")).parse(source.encode()).root_node
    if root.has_error:
        raise AssertionError(source)
    method = root.named_child(0).child_by_field_name("body").named_child(0)
    names = Bindings(method, "java")
    storage = {slot: declared(slot, "java", storage=True)
               for slot, *_ in names.locals_in_order()}
    flow = SimpleNamespace(ir=SimpleNamespace(bindings=names), storage=storage,
                           cycles=False, stable_copies=True, budget=_Budget())
    frame = GuardFrame({s: interval(*RANGES[t], frozenset()) for s, t in storage.items()})
    guards = []

    def visit(node):
        if node.type == "if_statement":
            guards.append(node.child_by_field_name("condition").named_child(0))
        for child in node.named_children:
            visit(child)

    visit(method)
    return flow, frame, guards


class CopySoundness(unittest.TestCase):
    def contains(self, datum, value):
        if datum.lower is not None:
            self.assertLessEqual(datum.lower, value)
        if datum.upper is not None:
            self.assertGreaterEqual(datum.upper, value)
        if datum.values:
            self.assertIn(value, datum.values)

    def test_both_edges(self):
        # Width is that of the Java operation, independent of long storage.
        cases = (
            ("byte", "x + 2147483647", I-1, 32),
            ("short", "x - -2147483648", I, 32),
            ("char", "0x7fffffff + x", I-1, 32),
            ("int", "x + 1", 1, 32),
            ("int", "x + 1L", 1, 64),
            ("int", "x - +1", -1, 32),
            ("int", "x + -2147483648", -I, 32),
            ("int", "x - 0xffffffff", 1, 32),
            ("long", "x + 9223372036854775807L", L-1, 64),
            ("long", "x - -9223372036854775808L", L, 64),
            ("long", "x + -0xffffffff", 1, 64),
        )
        for kind, expr, delta, bits in cases:
            lo, hi = RANGES[kind]
            samples = {lo, lo+1, hi-1, hi, -1, 0, 1}
            for op, compare in (("<", operator.lt), ("==", operator.eq), (">=", operator.ge)):
                body = f"long a = {expr}; long b = a; if (b {op} x) {{}}"
                flow, base, (guard,) = example(kind, body)
                b, x = guard.named_children
                names = flow.ir.bindings
                for yes in (False, True):
                    with self.subTest(source=body, kind=kind, yes=yes):
                        frame = base.copy()
                        reachable = refine(flow, frame, guard, yes)
                        self.assertTrue(frame.copy_guards)
                        bounds = difference(flow, frame, b, x)
                        for value in samples:
                            stored = signed(value + delta, bits)
                            if not lo <= value <= hi or compare(stored, value) != yes:
                                continue
                            self.assertTrue(reachable)
                            self.contains(frame.env[names.declaration(x)], value)
                            self.contains(frame.env[names.declaration(b)], stored)
                            self.assertIsNotNone(bounds)
                            self.assertLessEqual(bounds[0], stored-value)
                            self.assertGreaterEqual(bounds[1], stored-value)

    def test_inverted_guard_and_join(self):
        flow, base, (guard,) = example("int", "long b=x+1; if (!(b < x)) {}")
        yes, no = base.copy(), base.copy()
        self.assertTrue(refine(flow, yes, guard, True))
        self.assertTrue(refine(flow, no, guard, False))
        x = next(s for s in base.env if s.text == b"x")
        self.assertEqual(yes.env[x].upper, I-2)
        self.assertEqual(no.env[x].values, (I-1,))
        for joined in (yes.merged(no), no.merged(yes), yes.merged(no, widen=True)):
            self.contains(joined.env[x], I-1)
            self.contains(joined.env[x], -I)
            self.assertFalse(any(op != "==" for _, op, _ in joined.copy_guards))

    def test_sibling_scopes(self):
        flow, frame, guards = example("int", """
            { long b=x+1; if (b<x) {} }
            { long b=x-1; if (b>x) {} }
        """)
        slots = []
        for guard, expected in zip(guards, (I-1, -I), strict=True):
            b, x = guard.named_children
            slots.append(flow.ir.bindings.declaration(b))
            edge = frame.copy()
            self.assertTrue(refine(flow, edge, guard, True))
            self.assertEqual(edge.env[flow.ir.bindings.declaration(x)].values, (expected,))
        self.assertNotEqual(*slots)

    def test_refuse_unstable_or_unsupported_copy(self):
        for init in ("long b=x; x++;", "long b=x; b+=1;", "long b=-x;",
                     "int a=x+1; long b=a-1L;", "long b=x; if (x>0) b=0;"):
            with self.subTest(init=init):
                flow, frame, guards = example("int", init + " if (b<x) {}")
                b, x = guards[-1].named_children
                self.assertIsNone(stable_copy(flow, b))
                self.assertIsNone(difference(flow, frame, b, x))
                self.assertTrue(refine(flow, frame, guards[-1], True))
                self.assertFalse(frame.copy_guards)

    def test_fallback(self):
        for mode in ("cycle", "budget", "disabled"):
            with self.subTest(mode=mode):
                body = "long b=x+1; if (b<x) {}"
                if mode == "cycle":
                    body = "int i=0; while (i<2) {" + body + " i++; }"
                flow, frame, (guard,) = example("int", body)
                flow.cycles = mode == "cycle"
                flow.stable_copies = mode != "disabled"
                if mode == "budget":
                    flow.budget.remaining = 16
                before = frame.env.copy()
                self.assertTrue(refine(flow, frame, guard, True))
                self.assertIsNone(difference(flow, frame, *guard.named_children))
                self.assertEqual(frame.env, before)

    def test_negated_hex_minimum(self):
        # Java negates the int literal before promoting it to long.
        flow, frame, (guard,) = example("long", "long b=x + -0x80000000; if (b<x) {}")
        b, x = guard.named_children
        for value in (-L, 0, L-1):
            stored = signed(value-I, 64)
            edge = frame.copy()
            self.assertTrue(refine(flow, edge, guard, stored < value))
            self.contains(edge.env[flow.ir.bindings.declaration(b)], stored)
            self.contains(edge.env[flow.ir.bindings.declaration(x)], value)
            bounds = difference(flow, edge, b, x)
            if bounds is not None:
                self.assertLessEqual(bounds[0], stored-value)
                self.assertGreaterEqual(bounds[1], stored-value)

    def test_branch_budget_keeps_all_overflow_cases(self):
        flow, frame, (guard,) = example("int", """
            long a=x+1; long b=x-1;
            if (a!=x && b!=x) {}
        """)
        before = frame.env.copy()
        self.assertTrue(refine(flow, frame, guard, True))
        self.assertTrue(frame.copy_guards)
        self.assertEqual(frame.env, before)
