"""Parse inert arithmetic examples without loading or compiling Java."""
import unittest

from tree_sitter import Parser

from jstring.decision_errors import Exhausted
from jstring.guard_values import UnmodeledCondition
from jstring.java_constant_hosts import validate
from jstring.languages import grammar


def _root(source):
    return Parser(grammar("java")).parse(source.encode()).root_node


def _binding(source):
    root = _root(source)
    return root, root.named_children[-1].child_by_field_name("name")


_SCALE = "public class Scale { public static final int N = 2; }"
_AREA = "class Area { int square() { return Scale.N * Scale.N; } }"


class ConstantHosts(unittest.TestCase):
    def test_chain(self):
        root = _root("package a; import b.*; " + _AREA.replace("Area", "Area extends Base"))
        providers = [_binding("package b; import c.*; " + _SCALE)]
        parents = [_binding("package a; import c.Top; class Base extends Top { Base() {} }"),
                   _binding("package c; public class Top { int two(){ return 1+1; } }")]
        charges = []
        self.assertIsNone(validate(root, providers, parents, charges.append))
        self.assertEqual(charges, [root.descendant_count] +
                         [r.descendant_count for r, _ in providers + parents])
        for chain in ([], parents[:1], parents[::-1]):
            with self.assertRaises(UnmodeledCondition):
                validate(root, providers, chain, charges.append)

    def test_visibility(self):
        for prefix in ("import b.*;", "import c.*; import b.Scale;", "package b;"):
            validate(_root(prefix + _AREA), [_binding("package b;" + _SCALE)], [], int)
        for prefix in ("", "import b.*; import c.*;", "import static b.Scale.*;",
                       "import c.Scale; import b.*;", "import b.Scale; import c.Scale;",
                       "import b.Area; import b.*;", r"/* \u000a */ import b.*;"):
            with self.subTest(prefix=prefix), self.assertRaises(UnmodeledCondition):
                validate(_root(prefix + _AREA), [_binding("package b;" + _SCALE)], [], int)

    def test_invalid_shapes(self):
        provider = _binding(_SCALE)
        for source in ("class Area<T>{}", "class Area implements X {}", "class Scale {}",
                       "class Area { void f(){class X{}} }", "class A {} class B {}", "class A {"):
            with self.subTest(source=source), self.assertRaises(UnmodeledCondition):
                validate(_root(source), [provider], [], int)
        for source in ("class Base {int x;}", "class Base {class X{}}", "final class Base {}",
                       "class Base extends Top {}", "class Base<T>{}", "package b; class Base {}"):
            with self.subTest(source=source), self.assertRaises(UnmodeledCondition):
                validate(_root("class Area extends Base {}"), [provider], [_binding(source)], int)
        for bindings in ([], [provider, provider], [(provider[0], _binding(_SCALE)[1])],
                         [_binding("class Scale {}")], [_binding("public class Scale extends X {}")]):
            with self.assertRaises(UnmodeledCondition):
                validate(_root(_AREA), bindings, [], int)

    def test_limits(self):
        for source in (" " * 65536 + _AREA, "class Area {" + "int x;" * 1100 + "}"):
            with self.assertRaises(Exhausted):
                validate(_root(source), [_binding(_SCALE)], [], int)
