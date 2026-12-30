"""The local C++ scalar pass does not need a resolver or an index."""
import unittest

from tree_sitter import Parser

from jstring.decision_errors import Exhausted, Unsupported
from jstring.inspection import _Unit
from jstring.languages import grammar
from jstring.scalar_aliases import trace


def _example(body, params="int width, bool filled", suffix=""):
    source = f"int shape({params}) {{ {body} }} {suffix}"
    tree = Parser(grammar("cpp")).parse(source.encode())
    owner = tree.root_node.named_child(0)
    pending = [owner]
    while pending:
        node = pending.pop()
        if node.type == "call_expression" and node.child_by_field_name("function").text == b"paint":
            return _Unit(owner, "cpp"), tuple(node.child_by_field_name("arguments").named_children)
        pending.extend(node.named_children)
    raise AssertionError("missing paint call in example")


def _text(nodes):
    return [node.text.decode() for node in nodes]


class ScalarAliases(unittest.TestCase):
    def test_shared_writes_and_snapshot_copies(self):
        unit, args = _example("""
            int x = width;
            int &a = (x);
            int &b = a;
            int saved = b;
            b = 3;
            return paint(x, saved, (a + width) * 2, !filled);
        """)
        current, saved, mixed, flag = trace(unit, args)
        self.assertEqual(_text(current.leaves), ["3"])
        self.assertEqual(_text(current.writes), ["b"])
        self.assertEqual(_text(current.aliases), ["a", "x", "b", "a"])
        self.assertEqual(_text(saved.leaves), ["width"])
        self.assertEqual(saved.leaves[0].parent.type, "parameter_declaration")
        self.assertEqual(_text(saved.reads), ["width", "b", "saved"])
        self.assertEqual(_text(saved.writes), ["x", "saved"])
        self.assertEqual(_text(mixed.leaves), ["width", "3", "2"])
        self.assertEqual(_text(flag.leaves), ["filled"])
        self.assertEqual(trace(unit, args, (3, 1)), (flag, saved))
        self.assertEqual(trace(unit, args[1:2]), (saved,))

    def test_boolean_alias_and_duplicate_reads(self):
        origin, = trace(*_example("bool &r = filled; r = true; paint(r == filled); return 0;"))
        self.assertEqual(_text(origin.leaves), ["true"])
        self.assertEqual(_text(origin.reads), ["r", "filled"])

    def test_previous_call_only_exposes_slots_it_touches(self):
        unit, args = _example("int x = width; int &r = x; adjust(r + 1); return paint(width, x);")
        self.assertEqual(_text(trace(unit, args[:1])[0].leaves), ["width"])
        with self.assertRaises(Unsupported):
            trace(unit, args)
        restored, = trace(*_example("int &r = width; adjust(r); width = 9; return paint(r);"))
        self.assertEqual(_text(restored.leaves), ["9"])

    def test_reject_unproven_origins(self):
        for body in (
            "adjust(width); width = 2; adjust(0); return paint(width);",
            "adjust(width); int x = width; width = 2; return paint(x);",
            "int *p = &width; return paint(width);",
            "int &&r = 3; return paint(r);",
            "bool &r = width; return paint(r);",
            "int &r = width + 1; return paint(r);",
            "int x = x; return paint(x);",
            "int x; return paint(x);",
            "int x = width; { int x = 5; } return paint(x);",
            "if (filled) width = 1; return paint(width);",
            "width += 1; return paint(width);",
            "return paint(width, width++);",
            "return paint(width, adjust(width));",
            "return paint(width, &width);",
            "return paint(width, 3.5);",
        ):
            with self.subTest(body=body), self.assertRaises(Unsupported):
                unit, args = _example(body)
                trace(unit, args[:1])

    def test_require_local_snapshot_and_plain_signature(self):
        unit, args = _example("return paint(width);")
        other, _ = _example("return paint(width);")
        with self.assertRaises(Unsupported):
            trace(other, args)
        with self.assertRaises(Unsupported):
            trace(*_example("return paint(width);", params="int &width"))
        with self.assertRaises(Unsupported):
            trace(*_example("return paint(width);", suffix="int unfinished("))
        with self.assertRaises(Unsupported):
            trace(unit, args, (False,))

    def test_limits_and_unexpected_errors(self):
        with self.assertRaises(Exhausted):
            trace(*_example("return paint(" + "(" * 50 + "width" + ")" * 50 + ");"))

        def broken_budget(cost):
            raise RuntimeError("unexpected")

        with self.assertRaisesRegex(RuntimeError, "unexpected"):
            trace(*_example("return paint(width);"), spend=broken_budget)
