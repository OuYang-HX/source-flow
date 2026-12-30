"""Parse only synthetic drawing examples. No Java execution."""
import unittest
from types import SimpleNamespace

from tree_sitter import Language, Parser
import tree_sitter_java

from jstring.constant_members import MemberScalars
from jstring.decision_errors import Exhausted
from jstring.guard_values import UnmodeledCondition
from jstring.model import children


def draw(members, condition, *, method="static void plot()", prelude="", foreign=False, **limits):
    text = f"class Canvas {{ {members} {method} {{ {prelude} assert {condition}; }} }}"
    root = Parser(Language(tree_sitter_java.language())).parse(text.encode()).root_node
    assert not root.has_error
    fn = children(children(root)[0].child_by_field_name("body"))[-1]
    body = children(fn.child_by_field_name("body"))
    expr = children(body[-1])[0]
    params = {p.child_by_field_name("name").text: p.child_by_field_name("name")
              for p in children(fn.child_by_field_name("parameters"))}
    slots = [(s.child_by_field_name("declarator").child_by_field_name("name"),) for s in body[:-1]]
    bindings = SimpleNamespace(locals_in_order=lambda: slots, declaration=lambda n: params.get(n.text))
    unit = SimpleNamespace(node=fn, lang="java", bindings=bindings, ir=SimpleNamespace(bindings=bindings))
    flow = SimpleNamespace(ev=SimpleNamespace(root_of=lambda _: root))
    engine = MemberScalars("Canvas.java", unit, flow, **limits)
    if foreign:
        helper = children(children(root)[0].child_by_field_name("body"))[1]
        expr = children(children(helper.child_by_field_name("body"))[0])[0]
    engine.operands(expr)
    env = {slot: {(bool, True): 1, (bool, False): 2} for slot in params.values()}
    return engine.evaluate(expr, env, 3)


FIELD = "private static final int dots = 2;"
STEP = "private static int step(int n) { return n + dots; }"


class ConstantMembers(unittest.TestCase):
    def test_fields(self):
        members = FIELD + """
          private static final int count = Canvas.dots + 1;
          private static final boolean ready = count == 3;
          private static final String mark = "o";
          private static final String row = Canvas.mark + mark;
        """
        self.assertEqual(draw(members, "ready && Canvas.row.length() == dots"), {(bool, True): 3})

    def test_helper_masks(self):
        members = FIELD + STEP + """
          private static boolean fits(boolean enabled, int n) {
            return enabled && Canvas.step(n) == 5;
          }
        """
        self.assertEqual(draw(members, "fits(show, step(1))", method="void plot(boolean show)"),
                         {(bool, True): 1, (bool, False): 2})

    def test_unrelated_member(self):
        self.assertEqual(draw(FIELD + "int width;", "Canvas.dots == 2"), {(bool, True): 3})

    def test_refusal(self):
        for members, expr in [
            ("private static int dots = 2;", "dots == 2"),
            ("private final int dots = 2;", "Canvas.dots == 2"),
            ("private static final int dots;", "dots == 2"),
            ("private static final int dots = Canvas.dots;", "dots == 2"),
            ("private static final int sum = Canvas.dots;" + FIELD, "sum == 2"),
            (FIELD, "Frame.dots == 2"),
            (FIELD, "true || missing == 2"),
            (FIELD, "true || dots++ == 2"),
            (FIELD, "true || (dots = 2) == 2"),
            (FIELD + STEP, "step(true) == 3"),
            (FIELD + STEP, "step() == 3"),
            (FIELD + STEP + "private static int step() {return 1;}", "step(1) == 3"),
            (FIELD + "private int step(int n){return n;}", "step(1) == 1"),
            (FIELD + "private static int step(int dots){return dots;}", "step(1) == 1"),
            ("private static int step(int n){return step(n);}", "true || step(1) == 1"),
            ("private static int step(int n){return n++;}", "step(1) == 1"),
            ("private static int step(int n){return n;}" +
             "private static final int dots = step(2);", "dots == 2"),
        ]:
            with self.subTest(expr=expr, members=members), self.assertRaises(UnmodeledCondition):
                draw(members, expr)

    def test_shadow(self):
        with self.assertRaises(UnmodeledCondition):
            draw(FIELD, "dots", method="static void plot(boolean dots)")
        with self.assertRaises(UnmodeledCondition):
            draw(FIELD, "Canvas.dots == 2", prelude="int Canvas = 1;")

    def test_other_method_scope(self):
        with self.assertRaises(UnmodeledCondition):
            draw(FIELD + "private static int size(){return dots;}", "true", foreign=True)

    def test_limits(self):
        with self.assertRaises(Exhausted):
            draw(FIELD, "dots == 2", budget=1)
        with self.assertRaises(Exhausted):
            draw(FIELD + STEP, "step(1) == 3", max_depth=2)
        with self.assertRaises(Exhausted):
            draw(FIELD + "private static final int size = dots;", "size == 2", max_depth=2)
