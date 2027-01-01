"""Same-file drawing members, receiver types and Java initialization order."""

from unittest import TestCase

from tests.test_java_observed_pairs import decision


class JavaObservedMembers(TestCase):
    def check(self, body, helpers, expected):
        result = decision(body + " show(x,y);", helpers=helpers)
        fact = result.answer["facts"]["object_paths"]
        self.assertEqual(fact["relation"], expected, fact.get("reasons"))

    def test_chain_from_new_through_returned_brush(self):
        helpers = """
        static class Brush { Object ink() { return this; } }
        static class Dot { Brush brush() { return new Brush(); } }
        """
        self.check("Object x = new Dot().brush().ink(); Object y = new Dot().brush().ink();",
                   helpers, "distinct")

    def test_field_receiver_preserves_stored_identity(self):
        helpers = """
        static class Brush { Object ink() { return this; } }
        static class Dot { Brush tip; }
        """
        self.check("Dot dot = new Dot(); Brush tip = new Brush(); dot.tip = tip; "
                   "Object x = dot.tip.ink(); Object y = tip;", helpers, "must")

    def test_field_name_shadows_member_class(self):
        helpers = """
        static class Palette { static Object ink() { return new Object(); } }
        static class Brush { Object ink() { return this; } }
        static Brush Palette = new Brush();
        """
        self.check("Object x = Palette.ink(); Object y = Palette;", helpers, "must")

    def test_static_fields_and_blocks_interleave_in_source_order(self):
        helpers = """
        static class Tray {
            static Object ink = new Object();
            static { ink = new Object(); }
            static Object saved = ink;
            static { ink = new Object(); }
        }
        """
        self.check("Object x = Tray.saved; Object y = Tray.ink;", helpers, "distinct")
        earlier = helpers.replace("static Object saved = ink;\n            static { ink = new Object(); }",
                                  "static Object saved = ink;")
        self.check("Object x = Tray.saved; Object y = Tray.ink;", earlier, "must")

    def test_static_initialization_runs_once_across_method_calls(self):
        helpers = """
        static class Palette {
            static Object tone;
            static { tone = new Object(); }
            static Object current() { return tone; }
        }
        """
        self.check("Object x = Palette.current(); Object y = Palette.current();", helpers, "must")

    def test_first_static_write_keeps_the_assigned_object(self):
        helpers = """
        static class Sheet {
            static Object line = new Object();
            static { line = new Object(); }
        }
        """
        self.check("Object x = new Object(); Sheet.line = x; Object y = Sheet.line;",
                   helpers, "must")

    def test_argument_evaluation_precedes_static_method_class_initialization(self):
        helpers = """
        static Object shade = new Object();
        static class Panel {
            static { Sketch.shade = new Object(); }
            static Object echo(Object tone) { return tone; }
        }
        """
        # echo receives the original shade even though Panel replaces it before entry.
        self.check("Object x = Panel.echo(Sketch.shade); Object y = Sketch.shade;",
                   helpers, "distinct")

    def test_static_initializer_uses_returned_receiver(self):
        helpers = """
        static class Brush { Object ink() { return this; } }
        static class Tray {
            static Brush tip = new Brush();
            static Brush brush() { return tip; }
            static Object sample = brush().ink();
        }
        """
        self.check("Object x = Tray.sample; Object y = Tray.tip;", helpers, "must")

    def test_missing_receiver_type_cannot_be_inferred_from_method_name(self):
        helpers = """
        static class Brush { Object ink() { return this; } }
        static class Dot { Object brush() { return new Brush(); } }
        """
        self.check("Object x = new Dot().brush().ink(); Object y = x;", helpers, "unknown")
