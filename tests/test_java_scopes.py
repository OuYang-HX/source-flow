"""Lexical receiver identities in inert studio methods."""

from unittest import TestCase
from unittest.mock import patch

from tree_sitter import Parser

from jstring.direct_calls import Unresolved
from jstring.java_scopes import JavaScopes
from jstring.languages import grammar


def _lesson(body, header="void paint()"):
    data = ("class Studio { " + header + " { " + body + " } }").encode()
    root = Parser(grammar("java")).parse(data).root_node
    if root.has_error:
        raise AssertionError(root)
    method = root.named_child(0).child_by_field_name("body").named_child(0)

    def name(fragment, word="ink"):
        start = data.index(fragment.encode()) + fragment.encode().index(word.encode())
        return root.descendant_for_byte_range(start, start + len(word.encode()))

    return JavaScopes(method), name


class JavaScopesTest(TestCase):
    def test_order_siblings_and_declarators(self):
        scope, at = _lesson("""
            ink.before();
            { Ink ink = ink.mix(), second = ink.copy(); ink.first(); }
            { Ink ink = blue; ink.next(); }
            ink.after();
        """)
        self.assertIsNone(scope.lookup(at("ink.before")))
        for use in ("ink.mix", "ink.copy", "ink.first"):
            self.assertEqual(scope.lookup(at(use)), at("Ink ink = ink.mix"))
        self.assertEqual(scope.lookup(at("ink.next")), at("Ink ink = blue"))
        self.assertIsNone(scope.lookup(at("ink.after")))

    def test_parameter_and_unrelated_scopes(self):
        scope, at = _lesson("""
            try (Paper p = sheets.open()) { ink.draw(); }
            catch (Smudge s) { ink.erase(); }
            switch (shade) { case 1: Ink spare = blue; break; default: ink.finish(); }
        """, "void paint(Ink ink)")
        for use in ("ink.draw", "ink.erase", "ink.finish"):
            self.assertEqual(scope.lookup(at(use)), at("Ink ink"))

    def test_traditional_for(self):
        scope, at = _lesson("""
            for (Ink ink = red; ink.ready(); ink.step()) { ink.dot(); }
            ink.end();
        """)
        for use in ("ink.ready", "ink.step", "ink.dot"):
            self.assertEqual(scope.lookup(at(use)), at("Ink ink"))
        self.assertIsNone(scope.lookup(at("ink.end")))

    def test_enhanced_for(self):
        scope, at = _lesson("for (Ink ink : ink.palette()) ink.stroke(); ink.stop();")
        self.assertIsNone(scope.lookup(at("ink.palette")))
        self.assertEqual(scope.lookup(at("ink.stroke")), at("Ink ink"))
        self.assertIsNone(scope.lookup(at("ink.stop")))

    def test_resource_scope_stops_before_handlers(self):
        scope, at = _lesson("""
            try (Ink ink = ink.open(); Paper next = ink.sheet()) { ink.fill(); }
            catch (Smudge ink) { ink.clean(); }
            catch (Spill spill) { ink.dry(); }
            finally { ink.close(); }
            ink.finish();
        """)
        for use in ("ink.open", "ink.sheet", "ink.fill"):
            self.assertEqual(scope.lookup(at(use)), at("Ink ink"))
        self.assertEqual(scope.lookup(at("ink.clean")), at("Smudge ink"))
        for use in ("ink.dry", "ink.close", "ink.finish"):
            self.assertIsNone(scope.lookup(at(use)))

    def test_existing_resource_keeps_formal_identity(self):
        scope, at = _lesson("try (ink) { ink.fill(); }", "void paint(Ink ink)")
        self.assertEqual(scope.lookup(at("ink.fill")), at("Ink ink"))

    def test_ambiguous_names_are_local_failures(self):
        for body in (
            "if (sample instanceof Ink ink) { ink.draw(); }",
            "if (!(sample instanceof Ink ink)) return; ink.draw();",
            "switch (shade) { case 0: Ink ink = red; case 1: ink.draw(); }",
            "class ink {} ink.draw();",
            "Runnable brush = () -> ink.draw();",
            "class Brush { void wash() { ink.draw(); } }",
            "try { dip(); } catch (Spill | Smudge ink) { ink.draw(); }",
            "Ink ink = red; { Ink ink = blue; ink.draw(); }",
        ):
            with self.subTest(body=body):
                scope, at = _lesson(body + " pen.finish();", "void paint(Pen pen)")
                self.assertRaises(Unresolved, scope.lookup, at("ink.draw"))
                self.assertEqual(scope.lookup(at("pen.finish", "pen")), at("Pen pen", "pen"))

    def test_switch_block_isolation_and_snapshot_identity(self):
        body = "switch (tone) { case 0: Ink ink = red; break; } ink.draw();"
        scope, at = _lesson(body)
        _, other = _lesson(body)
        self.assertIsNone(scope.lookup(at("ink.draw")))
        self.assertRaises(Unresolved, scope.lookup, other("ink.draw"))

    def test_name_budget_and_lazy_reuse(self):
        body = "{ Ink ink = red; } { Ink ink = blue; } ink.draw(); pen.finish();"
        scope, at = _lesson(body, "void paint(Pen pen)")
        with patch("jstring.java_scopes._CANDIDATES", 1):
            self.assertRaises(Unresolved, scope.lookup, at("ink.draw"))
        self.assertRaises(Unresolved, scope.lookup, at("ink.draw"))
        self.assertEqual(scope.lookup(at("pen.finish", "pen")), at("Pen pen", "pen"))

    def test_method_budgets_never_leave_a_partial_answer(self):
        for limit in ("_NODES", "_DEPTH"):
            scope, at = _lesson("ink.draw();")
            with patch("jstring.java_scopes." + limit, 0):
                self.assertRaises(Unresolved, scope.lookup, at("ink.draw"))
            self.assertRaises(Unresolved, scope.lookup, at("ink.draw"))
