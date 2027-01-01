"""Identity of drawing exceptions carried to a paired observation."""
from unittest import TestCase

from tests.test_java_observed_pairs import decision


class JavaObservedThrows(TestCase):
    def check(self, body, relation, **options):
        fact = decision(body, **options).answer["facts"]["object_paths"]
        self.assertEqual(fact["relation"], relation, fact.get("reasons"))

    def test_direct_allocation_and_catch_alias(self):
        self.check("""
            try { throw new IllegalArgumentException(); }
            catch (RuntimeException x) {
                Object y = x;
                show(x,y);
            }
        """, "must")

    def test_throw_existing_brush_exception(self):
        self.check("""
            RuntimeException x = new RuntimeException();
            try { throw x; }
            catch (RuntimeException y) { show(x,y); }
        """, "must")

    def test_helper_preserves_dynamic_class_and_original_identity(self):
        self.check("""
            IllegalArgumentException x = new IllegalArgumentException();
            try { tint(x); }
            catch (IllegalArgumentException y) { show(x,y); }
        """, "must", helpers="""
            static void tint(RuntimeException shade) { throw shade; }
        """)

    def test_inner_handler_rethrows_original_or_copy(self):
        for action in ("throw ink;", "RuntimeException copy = ink; throw copy;"):
            with self.subTest(action=action):
                self.check("""
                    IllegalArgumentException x = new IllegalArgumentException();
                    try {
                        try { throw x; }
                        catch (IllegalArgumentException ink) { %s }
                    } catch (RuntimeException y) { show(x,y); }
                """ % action, "must")

    def test_finally_can_replace_the_pending_object(self):
        body = """
            RuntimeException x = new RuntimeException();
            try {
                try { throw x; }
                finally { if (shade) { throw new RuntimeException(); } }
            } catch (RuntimeException y) { show(x,y); }
        """
        self.check(body, "may", params="boolean shade")
        self.check(body.replace("if (shade) ", ""), "distinct")

    def test_disjoint_handlers_reuse_name_at_one_allocation_site(self):
        self.check("""
            Object x;
            Object y;
            try { stripe(); return; }
            catch (RuntimeException ink) { x = ink; }
            try { stripe(); return; }
            catch (RuntimeException ink) { y = ink; }
            show(x,y);
        """, "distinct", helpers="""
            static void stripe() { throw new IllegalArgumentException(); }
        """)

    def test_implicit_exception_has_no_explicit_allocation(self):
        for statement in ("int n = Integer.parseInt(\"ochre\");", "throw null;"):
            with self.subTest(statement=statement):
                self.check("""
                    try { %s }
                    catch (RuntimeException x) {
                        Object y = x;
                        show(x,y);
                    }
                """ % statement, "unknown")

    def test_unmodeled_pigment_type_has_no_proved_identity(self):
        self.check("""
            try { throw new PigmentFault(); }
            catch (RuntimeException x) {
                Object y = x;
                show(x,y);
            }
        """, "unknown")
