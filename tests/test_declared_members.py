"""Parse synthetic candy colors only. No Java execution."""
from types import SimpleNamespace
from unittest import TestCase

import tree_sitter_java
from tree_sitter import Language, Parser

from jstring.constant_members import MemberScalars
from jstring.decision_errors import Exhausted
from jstring.guard_values import UnmodeledCondition
from jstring.model import children


def candy(members, condition, method="void sort()", **options):
    source = f"class Candy {{ {members} {method} {{ assert {condition}; }} }}"
    root = Parser(Language(tree_sitter_java.language())).parse(source.encode()).root_node
    assert not root.has_error
    fn = children(children(root)[0].child_by_field_name("body"))[-1]
    expr = children(children(fn.child_by_field_name("body"))[0])[0]
    params = {p.child_by_field_name("name").text: p.child_by_field_name("name")
              for p in children(fn.child_by_field_name("parameters"))}
    bindings = SimpleNamespace(locals_in_order=lambda: [], declaration=lambda n: params.get(n.text))
    unit = SimpleNamespace(node=fn, lang="java", bindings=bindings, ir=SimpleNamespace(bindings=bindings))
    flow = SimpleNamespace(ev=SimpleNamespace(root_of=lambda _: root))
    engine = MemberScalars("Candy.java", unit, flow, **options)
    engine.operands(expr)
    env = {slot: {(bool, True): 1, (bool, False): 2} for slot in params.values()}
    return engine.evaluate(expr, env, 3)


RED = "final int red = 3;"
TRUE = {(bool, True): 3}


class DeclaredMembers(TestCase):
    def test_opt_in(self):
        for opts in ({}, {"declared_members": False}):
            for item, expr in [(RED, "red == 3"), ("static " + RED, "Candy.red == 3"),
                               ("static boolean blue(){return true;}", "blue()")]:
                with self.subTest(opts=opts, item=item), self.assertRaises(UnmodeledCondition):
                    candy(item, expr, **opts)
            self.assertEqual(candy("private static " + RED, "red == 3", **opts), TRUE)
        for flag in (1, 0, None, "true"):
            with self.subTest(flag=flag), self.assertRaises(Exhausted):
                candy(RED, "true", declared_members=flag)

    def test_access_levels(self):
        for access in ("public", "protected", "", "private"):
            members = f"""
                {access} static final int red = 3;
                {access} static final String label = "red" + Candy.red;
                {access} static final boolean blue = red < 1;
                {access} static int size(int n) {{ return n + red; }}
                {access} static boolean fits() {{ return !blue && label.length() == Candy.size(1); }}
            """
            with self.subTest(access=access):
                self.assertEqual(candy(members, "Candy.fits()", "static void sort()", declared_members=True), TRUE)

    def test_instance(self):
        members = RED + """
            protected final String label = "red" + red;
            public final boolean bright = red > 0;
            static boolean fits(int count) { return count == 3; }
        """
        expr = "show && bright && this.bright && this.label.length() == red + 1 && fits(this.red)"
        self.assertEqual(candy(members, expr, "void sort(boolean show)", declared_members=True),
                         {(bool, True): 1, (bool, False): 2})

    def test_static_context(self):
        for expr in ("red == 3", "this.red == 3", "Candy.red == 3"):
            with self.subTest(expr=expr), self.assertRaises(UnmodeledCondition):
                candy(RED, expr, "static void sort()", declared_members=True)
        for suffix, expr in [
            ("static int count(){return red;}", "count()"),
            ("static int count(){return this.red;} static int size(){return count();}", "size()"),
            ("static final int blue = red;", "blue"),
            ("static final int blue = red; final int green = blue;", "green"),
        ]:
            with self.subTest(suffix=suffix), self.assertRaises(UnmodeledCondition):
                candy(RED + suffix, "red == 3 || " + expr + " == 3", declared_members=True)

    def test_unsupported(self):
        for members, expr in [
            (RED, "Candy.red"), (RED, "Other.red"), (RED, "other.red"),
            ("static " + RED, "Candy.super.red"),
            ("static int count(){return 3;}", "Candy.super.count()"),
            ("static " + RED, "this.red"), ("int red = 3;", "red"),
            ("static int red = 3;", "red"), ("final int red;", "red"),
            (RED + "final int blue = this.red;", "blue"),
            ("final int blue = red;" + RED, "blue"),
            ("static final int red = Candy.red;", "red"),
            ('final int red = "red".length();', "red"),
            ("static int count(){return 3;} final int red = true ? 3 : count();", "red"),
            ("int count(){return 3;}", "count()"),
            ("static int count(){return 3;} static int count(int n){return n;}", "count()"),
            (RED + "static int count(int red){return red;}", "count(3)"),
            ("static int count(){int n = 3; return n;}", "count()"),
            ("static int count(){return count();}", "count()"),
        ]:
            with self.subTest(members=members, expr=expr), self.assertRaises(UnmodeledCondition):
                candy(members, expr + " == 3", declared_members=True)
        with self.assertRaises(UnmodeledCondition):
            candy(RED, "this.red == 3", "void sort(boolean red)", declared_members=True)

    def test_limits(self):
        for opts in ({"budget": 1}, {"max_depth": 1}):
            with self.subTest(opts=opts), self.assertRaises(Exhausted):
                candy(RED, "this.red == 3", declared_members=True, **opts)
