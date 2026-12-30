"""Direct tests of the optional C++ read proof, without resolving either call."""
import unittest

from tree_sitter import Parser

from jstring.inspection import _Unit
from jstring.languages import grammar
from jstring.native_borrows import independent


def drawing(body, *, params="int x, int y", prefix=""):
    source = f"{prefix}\nvoid picture({params}) {{ {body} }}"
    tree = Parser(grammar("cpp")).parse(source.encode())
    owner = tree.root_node.named_children[-1]
    calls = {}
    stack = [owner]
    while stack:
        node = stack.pop()
        if node.type == "call_expression":
            calls[node.child_by_field_name("function").text] = node
        stack.extend(node.named_children)
    roots = tuple(calls[b"draw"].child_by_field_name("arguments").named_children)
    return _Unit(owner, "cpp"), calls[b"shade"], roots


class NativeBorrows(unittest.TestCase):
    def test_disjoint_and_snapshots(self):
        for body in (
            "shade(x); draw(y + 1);",
            "int z = x; shade(x); draw(z);",
            "shade(x); int z = y; draw(z, y);",
            "bool bright = y > 2; shade(x); draw(bright, true);",
            "draw(x); y = x + 1; shade(x);",
            "shade(y); draw(x); x = y;",
            "shade(x); return draw(y);",
        ):
            with self.subTest(body=body):
                self.assertTrue(independent(*drawing(body)))

    def test_all_selected_arguments(self):
        unit, call, roots = drawing("shade(x); draw(y, x);")
        self.assertTrue(independent(unit, call, roots[:1]))
        self.assertFalse(independent(unit, call, roots))
        self.assertFalse(independent(unit, call, roots[1:]))

    def test_possible_writes(self):
        for body in (
            "shade(x); draw((x));",
            "shade(y, (x)); draw(1 + x);",
            "shade(x); int z = x; y = z + 1; draw(y);",
            "shade(x); int z = x; z = 2; draw(z);",
            "shade(x + y); draw(y);",
            "shade(x); int z = y; z = x; draw(z);",
        ):
            with self.subTest(body=body):
                self.assertFalse(independent(*drawing(body)))

    def test_domain(self):
        for stmt in (
            "int &z = y;", "int *z = &y;", "auto z = y;", "static int z = 1;",
            "volatile int z = y;", "int x = 0;", "int z = z;", "int z = color;",
            "int z = y, w = x;", "auto z = [&]() { return y; };",
            "if (x) y = 1;", "while (x) y = 1;", "goto label; label: y = 2;",
            "return;", "save(y);", "brush.save(y);", "y++;", "x += y;",
            "int z = (x, y);", "int z = x ? y : 0;", "Color z = y;",
        ):
            with self.subTest(stmt=stmt):
                self.assertFalse(independent(*drawing(f"{stmt} shade(x); draw(y);")))
        for params in ("int &x, int y", "int x, bool *y", "Color x, int y", "int shade, int y"):
            with self.subTest(params=params):
                self.assertFalse(independent(*drawing("shade(1); draw(y);", params=params)))
        for prefix in ("#define shade paint", "int ink;", "void shade(int &x);",
                       "void shade(int x) {}", "void draw(int); void draw(bool);"):
            with self.subTest(prefix=prefix):
                self.assertFalse(independent(*drawing("shade(x); draw(y);", prefix=prefix)))

    def test_other_call_forms_and_tail(self):
        for body in (
            "shade(x); draw(scale(y));", "draw(shade(x), y);", "shade(x); draw(y++);",
            "shade(x); draw(y); while (x) x = 0;", "shade(x); draw(y); save(y);",
            "shade(x); draw(y); int &z = y;", "shade(x); draw(y); goto tail; tail: x = 0;",
        ):
            with self.subTest(body=body):
                self.assertFalse(independent(*drawing(body)))

    def test_input_identity_and_limits(self):
        body = "shade(x); draw(y + 1);"
        unit, call, roots = drawing(body)
        _, other, foreign = drawing(body)
        for invalid in ((), roots * 2, foreign, (roots[0].named_child(0),),
                        (call.child_by_field_name("arguments").named_child(0),)):
            self.assertFalse(independent(unit, call, invalid))
        self.assertFalse(independent(unit, other, roots))
        self.assertFalse(independent(_Unit(unit.node, "c"), call, roots))
        self.assertFalse(independent(*drawing("x = 1;" * 127 + body)))
        self.assertFalse(independent(*drawing("shade(x); draw(" + "y+" * 25 + "1);")))
