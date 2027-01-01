"""Drawing object identity across declared and runtime Java types."""

from unittest import TestCase

from tests.test_java_observed_pairs import decision


BRUSHES = """
    static class Brush {
        public Object ink() { return new Object(); }
    }
    static class Pen extends Brush {
        public Object ink() { return this; }
    }
"""


class JavaObservedTypes(TestCase):
    def check(self, body, helpers, expected, params=""):
        result = decision(body + " show(x,y);", helpers=helpers, params=params)
        fact = result.answer["facts"]["object_paths"]
        self.assertEqual(fact["relation"], expected, fact.get("reasons"))

    def test_public_override_on_base_local(self):
        self.check("Brush x = new Pen(); Object y = x.ink();", BRUSHES, "must")
        self.check("Brush x = new Brush(); Object y = x.ink();", BRUSHES, "distinct")

    def test_virtual_call_on_base_parameter(self):
        helpers = BRUSHES + """
        static Object dab(Brush tool) { return tool.ink(); }
        """
        self.check("Brush x = new Brush(); if (flag) { x = new Pen(); } Object y = dab(x);",
                   helpers, "may", params="boolean flag")

    def test_virtual_call_on_interface_parameter(self):
        helpers = """
        interface Tool { Object ink(); }
        static class Chalk implements Tool {
            public Object ink() { return this; }
        }
        static class Stick implements Tool {
            public Object ink() { return new Object(); }
        }
        static Object stroke(Tool tool) { return tool.ink(); }
        """
        self.check("Chalk x = new Chalk(); Object y = stroke(x);", helpers, "must")
        self.check("Stick x = new Stick(); Object y = stroke(x);", helpers, "distinct")

    def test_marker_interface_array_preserves_identity(self):
        helpers = """
        interface Pigment {}
        static class Ochre implements Pigment {}
        """
        self.check("Pigment[] tray = new Pigment[2]; Ochre x = new Ochre(); "
                   "tray[0] = x; tray[1] = new Ochre(); Pigment y = tray[0];",
                   helpers, "must")

    def test_hidden_base_field_is_not_folded_into_child_field(self):
        helpers = """
        static class Sheet { public Object tone; }
        static class Tile extends Sheet { public Object tone; }
        """
        self.check("Tile tile = new Tile(); Sheet sheet = tile; "
                   "sheet.tone = new Object(); tile.tone = new Object(); "
                   "Object x = sheet.tone; Object y = tile.tone;", helpers, "unknown")

    def test_same_arity_overload_requires_more_than_runtime_dispatch(self):
        helpers = """
        static class Dot {}
        static class Palette {
            public Object shade(Object mark) { return new Object(); }
            public Object shade(Dot mark) { return mark; }
        }
        """
        self.check("Palette tray = new Palette(); Dot x = new Dot(); Object y = tray.shade(x);",
                   helpers, "unknown")

    def test_successful_downcast_keeps_the_original_brush(self):
        self.check("Brush x = new Pen(); Pen y = (Pen) x;", BRUSHES, "must")

    def test_instanceof_branch_refines_both_possible_brushes(self):
        body = ("Brush x = new Brush(); if (flag) { x = new Pen(); } "
                "Object y = x; if (x instanceof Pen) { y = ((Pen) x).ink(); }")
        self.check(body, BRUSHES, "must", params="boolean flag")
        self.check(body.replace("Object y = x;", "Object y = new Object();"),
                   BRUSHES, "may", params="boolean flag")

    def test_unhidden_parent_slot_and_inherited_virtual_method(self):
        helpers = """
        static class Brush {
            Object tone;
            public Object ink() { return tone; }
        }
        static class Pen extends Brush {}
        """
        self.check("Pen pen = new Pen(); Brush brush = pen; Object x = new Object(); "
                   "brush.tone = x; Object y = pen.ink();", helpers, "must")

    def test_failed_cast_routes_to_catch(self):
        self.check("Brush x = new Brush(); Object y; "
                   "try { y = (Pen) x; } catch (ClassCastException e) { y = x; }",
                   BRUSHES, "must")
