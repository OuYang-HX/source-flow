"""Java drawing pairs observed together on each visit to one statement."""
from unittest import TestCase

from jstring import Inspector, Request


FILE = "Sketch.java"
OPTIONS = dict(scope="arguments", entry="paint", observer="show")
PANEL = "static void panel(Object x, Object y) { show(x,y); }"


def decision(body, *, params="", helpers="", options=OPTIONS):
    source = ("class Sketch {\n    // 绘画课\n"
              f"    static void paint({params}) {{ {body} }}\n"
              f"    {helpers}\n"
              "}\n")
    call = b"show(x,y)"
    start = source.encode("utf-8").index(call)
    request = Request(FILE, start, start + len(call), "object_paths", options)
    return Inspector({FILE: source}).decide(request)


class JavaObservedPairs(TestCase):
    def check(self, body, relation, count=None, **kwargs):
        result = decision(body, **kwargs)
        fact = result.answer["facts"]["object_paths"]
        self.assertEqual(fact["relation"], relation, fact.get("reasons"))
        if count is not None:
            self.assertEqual(len(fact["observations"]), count)

    def test_copy_and_independent_objects_at_entry(self):
        self.check("Object x = new Object(); Object y = x; show(x,y);", "must", 1)
        self.check("Object x = new Object(); Object y = new Object(); show(x,y);", "distinct", 1)

    def test_repeated_visits_keep_the_two_sides_together(self):
        setup = "Object a = new Object(); Object b = new Object(); "
        # Both columns contain a and b in each example. Only pairing differs.
        self.check(setup + "panel(a,b); panel(b,a);", "distinct", 2, helpers=PANEL)
        self.check(setup + "panel(a,a); panel(b,b);", "must", 2, helpers=PANEL)

    def test_mixed_pairs_on_one_input(self):
        body = "Object a = new Object(); Object b = new Object(); panel(a,b); panel(b,b);"
        self.check(body, "may", 2, helpers=PANEL)

    def test_argument_permutation_across_helpers(self):
        helpers = PANEL + """
        static void stripe(Object a, Object b, Object c) { panel(c,a); }
        static void ribbon(Object first, Object second) { stripe(second,first,second); }
        """
        self.check("ribbon(new Object(), new Object());", "must", 1, helpers=helpers)
        self.check("ribbon(new Object(), new Object());", "distinct", 1,
                   helpers=helpers.replace("panel(c,a)", "panel(c,b)"))

    def test_boolean_inputs_can_reach_different_visit_counts(self):
        body = ("Object a = new Object(); Object b = new Object(); "
                "panel(a,b); if (dark) { panel(a,a); }")
        self.check(body, "may", 3, params="boolean dark", helpers=PANEL)

    def test_one_allocation_expression_can_produce_distinct_objects(self):
        helpers = "static Object tile() { return new Object(); }"
        self.check("Object x = tile(); Object y = tile(); show(x,y);", "distinct", 1,
                   helpers=helpers)

    def test_early_return_and_unreachable_observation(self):
        body = ("if (dark) { return; } Object a = new Object(); "
                "if (light) { panel(a,a); }")
        self.check(body, "must", 1, params="boolean dark, boolean light", helpers=PANEL)
        self.check(body.replace("if (light)", "if (dark)"), "unknown",
                   params="boolean dark, boolean light", helpers=PANEL)

    def test_one_null_or_unknown_visit_blocks_a_definite_answer(self):
        setup = "Object a = new Object(); panel(a,a); "
        self.check(setup + "Object b = null; panel(a,b);", "unknown", helpers=PANEL)
        self.check(setup + "Object b = missingPaint(); panel(b,a);", "unknown", helpers=PANEL)

    def test_invalid_contract_roles(self):
        body = "Object x = new Object(); Object y = x; show(x,y);"
        for opts in (dict(scope="arguments", entry="paint"),
                     dict(scope="arguments", observer="show"),
                     dict(OPTIONS, entry="Sketch.paint"), dict(OPTIONS, observer="")):
            with self.subTest(options=opts):
                self.assertEqual(decision(body, options=opts).reason.value, "invalid_input")

    def test_enclosing_implementation_is_not_an_inert_observer(self):
        helpers = """
        static Object ink;
        static void show(Object p, Object q) { ink = q; }
        static class Layer {
            static void draw(Object a, Object b) {
                ink = a;
                show(a,b);
                Object x = ink, y = a;
                show(x,y);
            }
        }
        """
        self.check("Layer.draw(new Object(), new Object());", "unknown", helpers=helpers)

    def test_observation_declaration_must_be_binary_and_inert(self):
        body = "Object x = new Object(), y = x; show(x,y);"
        self.check(body, "must", helpers="static void show(Object a, Object b) {}")
        for header in ("static void show(Object a)", "static void show(Object a, int b)",
                       "static synchronized void show(Object a, Object b)", "void show(Object a, Object b)"):
            self.check(body, "unknown", helpers=header + " {}")

    def test_exhaustion_never_publishes_a_prefix(self):
        facts = decision("Object a = new Object(); panel(a,a); Object[] tray = new Object[65];",
                         helpers=PANEL).answer["facts"]["object_paths"]
        self.assertEqual((facts["status"], facts["relation"], facts["observations"]),
                         ("exhausted", "unknown", []))

    def test_unresolved_boolean_and_unsupported_pattern(self):
        body = "Object x = new Object(), y = x; if (x instanceof Sketch s) { y = s; } show(x,y);"
        self.check(body, "unknown")
        self.check("Object x = new Object(), y = x; show(x,y);", "unknown",
                   params="boolean a, boolean b, boolean c, boolean d, boolean e, boolean f")
