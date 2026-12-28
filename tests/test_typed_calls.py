"""Exact Java overloads, closed receivers and bounded scalar application."""
import json
import unittest

from jstring import Evaluator
from jstring.call_values import CallValues
from jstring.direct_calls import DirectCalls, Unresolved
from jstring.typed_calls import TypedCalls
from tests.test_direct_calls import locate


def query(sources, expression, **options):
    file = next(iter(sources))
    ev = Evaluator(sources)
    return TypedCalls(ev, **options), file, locate(ev, file, expression)


class TypedCallsTests(unittest.TestCase):
    def test_exact_types_arity_and_old_resolver(self):
        lib = ("package ui; public class Layout {"
               "public static int pad(){return 1;}"
               "public static int pad(int x){return x+2;}"
               "public static int pad(boolean x){return x?7:9;}"
               "public static int pad(double x){return 4;}"
               "public static int pad(int x,int y){return x+y;}}")
        for call, value in [("pad()", 1), ("pad(true)", 7), ("pad(2.0)", 4), ("pad(2,3)", 5),
                            ("pad(1+2)", 5), ("pad(pad(1))", 5), ("pad(w)", 6)]:
            with self.subTest(call=call):
                src = ("package app; import static ui.Layout.pad; class Page {"
                       "int draw(){var w=4;return " + call + ";}}")
                calls, file, node = query({"Page.java": src, "Layout.java": lib}, call)
                with self.assertRaises(Unresolved):
                    DirectCalls(calls.ev).resolve(file, node)
                target = calls.resolve(file, node)
                self.assertIs(target, calls.resolve(file, node))
                self.assertEqual(target.file, "Layout.java")
                fact = CallValues(calls.ev, calls).describe(file, node)
                self.assertTrue(fact["complete"], fact)
                self.assertEqual(fact["value"], value)

    def test_java_nominal_identity_and_return_types(self):
        for arg, expected in [("box", "Box"), ("new Box()", "Box"), ("label", "String"),
                              ('"layout"', "String"), ("gap", "long"), ("width()", "int")]:
            call = "pad(" + arg + ")"
            src = ("class Box{} class Page {"
                   "static int pad(Box x){return 1;} static int pad(String x){return 2;}"
                   "static int pad(int x){return 3;} static int pad(long x){return 4;}"
                   "static int width(){return 1;} int draw(Box box,String label,long gap){return " + call + ";}}")
            calls, file, node = query({"Page.java": src}, call)
            with self.subTest(arg=arg):
                target = calls.resolve(file, node)
                self.assertEqual(target.params[0].parent.child_by_field_name("type").text.decode(), expected)

    def test_closed_instances_in_supplied_sources(self):
        for cls, method in [("final", ""), ("", "final")]:
            lib = (f"package ui; public {cls} class Layout {{"
                   f"public {method} int pad(int n){{return n+2;}}"
                   f"public {method} int pad(boolean n){{return 5;}}}}")
            for call in ["new Layout().pad(3)", "view.pad(3)", "copy.pad(3)", "fresh.pad(3)"]:
                with self.subTest(call=call, cls=cls):
                    src = ("package app; import ui.Layout; class Page {"
                           "int draw(Layout view){var copy=view; var fresh=new Layout();return " + call + ";}}")
                    calls, file, node = query({"Page.java": src, "Layout.java": lib}, call)
                    fact = CallValues(calls.ev, calls).describe(file, node)
                    self.assertTrue(fact["complete"], fact)
                    self.assertEqual(fact["value"], 5)
                    self.assertEqual(fact["calls"][0]["file"], "Layout.java")

    def test_ambiguous_implicit_and_unsupported_signatures(self):
        for other, argument in [
            ("static int pad(int y){return y;}", "2"),
            ("static int pad(long x){return 2;}", "2.0"),
            ("static int pad(boolean x){return 3;}", "unknown"),
            ("static int pad(int... x){return 4;}", "2"),
            ("static <T> int pad(T x){return 5;}", "2"),
            ("static int pad(String x){return 6;}", "null"),
            ("static int pad(int[] x){return 7;}", "2"),
        ]:
            with self.subTest(other=other, argument=argument):
                call = f"pad({argument})"
                src = ("class Page {static int pad(int x){return x+1;}" + other +
                       "int draw(){return " + call + ";}}")
                calls, file, node = query({"Page.java": src}, call)
                for _ in range(2):
                    with self.assertRaises(Unresolved) as ctx:
                        calls.resolve(file, node)
                    self.assertNotIn(call, str(ctx.exception))

    def test_overridable_shadowed_and_effectful_receiver(self):
        cases = [
            ("class Box {int pad(int n){return n;}}", "Box b", "b.pad(3)"),
            ("final class Box extends Base {int pad(int n){return n;}}", "Box b", "b.pad(3)"),
            ("final class Box {private int pad(int n){return n;}}", "Box b", "b.pad(3)"),
            ("final class Box {int pad(int n){return n;}}", "Box Box", "Box.pad(3)"),
            ("class Box {} final class Tile {int pad(int n){return n;}}", "Tile Box", "Box.pad(3)"),
            ("final class Box {static int pad(int n){return n;}}", "Box b", "b.pad(3)"),
            ("final class Box {static int pad(int n){return n;}}", "", "new Box().pad(3)"),
            ("final class Box {int pad(int n){return n;}}", "", "new Box(size()).pad(3)"),
            ("final class Box {int pad(int n){return n;}}", "", "factory().pad(3)"),
        ]
        for lib, params, call in cases:
            with self.subTest(lib=lib, call=call):
                src = "class Page {int draw(" + params + "){return " + call + ";}}"
                calls, file, node = query({"Page.java": src, "Box.java": lib}, call)
                with self.assertRaises(Unresolved):
                    calls.resolve(file, node)

    def test_index_limits_and_snapshot_isolation(self):
        src = "class Page {int draw(){return Layout.pad(2);}}"
        lib = "class Layout {static int pad(int x){return x;} static int pad(){return 4;}}"
        files = {"Page.java": src, "Layout.java": lib}
        calls, file, node = query(files, "Layout.pad(2)")
        self.assertEqual(calls.resolve(file, node).file, "Layout.java")
        updated = calls.ev.updated({**files, "Layout.java": lib.replace("int x", "long x")})
        with self.assertRaises(Unresolved):
            TypedCalls(updated).resolve(file, node)
        self.assertEqual(calls.resolve(file, node).file, "Layout.java")
        with self.assertRaisesRegex(Unresolved, "index limit"):
            TypedCalls(calls.ev, max_nodes=0).resolve(file, node)

    def test_reject_null_and_mutated_receivers(self):
        for setup in ["Box b=null;", "Box b=new Box(); b=null;", "Box tmp=null; var b=tmp;"]:
            with self.subTest(setup=setup):
                src = ("final class Box {int pad(int n){return n;}} class Page {"
                       "int draw(){" + setup + " return b.pad(2);}}")
                calls, file, node = query({"Page.java": src}, "b.pad(2)")
                with self.assertRaises(Unresolved):
                    calls.resolve(file, node)

    def test_nested_dispatch_limit_is_independent_of_cached_inner_calls(self):
        inner = "pad(" * 12 + "1" + ")" * 12
        outer = "pad(" + inner + ")"
        src = ("class Page {static int pad(int n){return n;} static int pad(boolean b){return 3;}"
               "int draw(){return " + outer + ";}}")
        for warm in (False, True):
            with self.subTest(warm=warm):
                calls, file, node = query({"Page.java": src}, outer)
                nested = locate(calls.ev, file, inner)
                if warm:
                    calls.resolve(file, nested)
                with self.assertRaisesRegex(Unresolved, "nesting limit"):
                    calls.resolve(file, node)
                self.assertEqual(calls.resolve(file, nested).file, file)


class ApplyConstantsTests(unittest.TestCase):
    def test_application_matches_expression_and_detaches_evidence(self):
        src = ("def scale(w):return w*2\ndef pad(w):return scale(w)+1\n"
               "def draw(w):return pad(w)\ndef preview():return pad(3)")
        calls, file, site = query({"p.py": src}, "pad(w)")
        values = CallValues(calls.ev, calls)
        self.assertFalse(values.describe(file, site)["complete"])
        fact = values.apply_constants(file, site, (3,))
        self.assertEqual(fact["value"], 7)
        self.assertEqual(len(fact["calls"]), 2)
        self.assertEqual(len(values._memo), 2)
        known = locate(calls.ev, file, "pad(3)")
        self.assertEqual(values.describe(file, known), values.apply_constants(file, known, (3,)))
        self.assertEqual(len(values._memo), 2)
        fact["calls"][1]["line"] = -1
        self.assertEqual(values.apply_constants(file, site, (3,))["calls"][1]["line"], 1)

    def test_strict_scalars_and_typed_keys(self):
        calls, file, site = query({"p.py": "def keep(x):return x\ndef draw(w):return keep(w)"}, "keep(w)")
        values = CallValues(calls.ev, calls)
        for value in [True, 1, 1.0, 0.5]:
            fact = values.apply_constants(file, site, (value,))
            self.assertTrue(fact["complete"], fact)
            self.assertIs(type(fact["value"]), type(value))
            self.assertEqual(fact["value"], value)
        self.assertEqual(len(values._memo), 4)
        for bad in [(), (1, 2), ("private",), (None,), ([],), (2**60,), (float("inf"),),
                    (float("nan"),), (-0.0,), (2.0**-80,), [1], None]:
            fact = values.apply_constants(file, site, bad)
            self.assertFalse(fact["complete"], fact)
            self.assertNotIn("value", fact)
            self.assertNotIn("private", json.dumps(fact))
        self.assertFalse(values.apply_constants("other.py", site, (1,))["complete"])
        self.assertFalse(values.apply_constants(file, calls.ev.root_of(file), (1,))["complete"])

    def test_java_argument_checks_and_cache_replay(self):
        src = ("class Page {static int scale(int x){return x*2;} static int pad(int x){return scale(x)+1;}"
               "static int pad(boolean b){return 2;} static int width(int x){return pad(x);}"
               "int draw(int n){return width(n);}}")
        calls, file, site = query({"Page.java": src}, "width(n)")
        inner = locate(calls.ev, file, "pad(x)")
        for limits in ({"max_calls": 2}, {"max_depth": 2}):
            values = CallValues(calls.ev, calls, **limits)
            cold = values.apply_constants(file, site, (3,))
            self.assertFalse(cold["complete"])
            self.assertIn("limit exceeded", cold["reasons"][0])
            self.assertEqual(values.apply_constants(file, inner, (3,))["value"], 7)
            self.assertEqual(values.apply_constants(file, site, (3,)), cold)
            self.assertFalse(values.apply_constants(file, inner, (True,))["complete"])
            self.assertFalse(values.apply_constants(file, inner, (3.0,))["complete"])
