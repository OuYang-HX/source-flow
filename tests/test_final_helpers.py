"""Pure painting examples, inspected as text only."""
import unittest

from jstring import Inspector


OPTIONS = dict(members="nonvirtual", loops="structured", integers="java32")


def painting(members, condition="ink(1)", *, owner="class Art", entry=""):
    text = (f"{owner} {{\n{members}\n{entry} void paint(boolean blue) {{ "
            f"assert {condition}; }} }}")
    view = Inspector({"Art.java": text})
    start = text.index("assert ")
    end = text.index(";", start) + 1

    def inspect(*, contract=OPTIONS, **options):
        return view.assess("Art.java", start, end, fact="finite_assertions",
                           contract={**contract, **options})["facts"]["finite_assertions"]
    return inspect


class FinalHelpers(unittest.TestCase):
    def test_nested_and_cache(self):
        read = painting("""final int edge = 1;
private int shade(final int n) { return n + this.edge; }
static int tone(int n) { return n << 32; }
final boolean ink(int n, boolean dark) { return dark && this.shade(tone(n)) < 0; }""",
                        "ink(2147483647, blue)")
        previous = read(members="declared")
        self.assertFalse(previous["complete"])
        result = read()
        self.assertTrue(result["complete"], result["reasons"])
        self.assertEqual(result["enabled"]["failureRows"], [0])
        self.assertEqual(result["disabled"]["checked"], 0)
        self.assertEqual({(e["role"], e["line"]) for e in result["evidence"]},
                         {("instance helper", 5), ("instance helper", 3),
                          ("static helper", 4), ("constant field", 2)})
        self.assertIn("complete unambiguous same-class bindings and initialized receiver",
                      result["assumptions"])
        result["evidence"].clear()
        self.assertEqual(len(read()["evidence"]), 4)
        self.assertEqual(previous, read(members="declared"))
        self.assertFalse(read(members="private")["complete"])

    def test_final_class_and_short_circuit(self):
        read = painting("""int ratio(int n) { return 4 / n; }
boolean ink(int n) { return n == 0 || ratio(n) > 0; }""",
                        "this.ink(blue ? 0 : 2)", owner="final class Art")
        self.assertEqual(read()["enabled"]["verdict"], "always-pass")
        skipped = painting("private boolean ink(int n) { return 1 / n > 0; }",
                           "true || this.ink(0)")()
        self.assertTrue(skipped["complete"])
        self.assertEqual(skipped["evidence"], [])

    def test_binding_limits(self):
        helper = "private boolean ink(int n) { return n > 0; }"
        for read in [
            painting(helper, entry="static"),
            painting(helper, "Art.ink(1)"),
            painting(helper, "other.ink(1)"),
            painting(helper, "this.ink(true)"),
            painting(helper, "this.ink()"),
            painting(helper, owner="class Art extends Canvas"),
            painting(helper, owner="final class Art implements Canvas"),
            painting(helper.replace("private", "public")),
            painting(helper + " private boolean ink() { return true; }"),
            painting(helper + " class Brush {}"),
            painting(helper + " Object brush = new Object() {};"),
            painting(helper + " static boolean sky() { return ink(1); }", "ink(1) && sky()"),
            painting("private boolean ink(int n) { return unknown(n); }"),
            painting("private boolean ink(int n) { return true || this.ink(n); }"),
            painting("private boolean ink(int n) { return n++ > 0; }"),
            painting("private boolean ink(int n) { int hue = n; return hue > 0; }"),
            painting("private boolean ink(int n) { return n; }"),
            painting("private boolean ink(int n) { return blue; }"),
            painting("int hue = 1; private boolean ink(int n) { return this.hue == n; }"),
            painting("final int hue = 1; static boolean ink(int n) { return hue == n; }"),
            painting("private boolean equals(int n) { return n > 0; }", "equals(1)"),
        ]:
            with self.subTest(read=read):
                answer = read()
                self.assertFalse(answer["complete"], answer)
                self.assertNotIn("evidence", answer)

    def test_arity_budget(self):
        for size in (8, 9):
            params = ", ".join(f"int n{i}" for i in range(size))
            args = ", ".join("1" for _ in range(size))
            result = painting(f"private boolean ink({params}) {{ return n0 > 0; }}",
                              f"ink({args})")()
            self.assertEqual(result["status"], "solved" if size == 8 else "exhausted")

    def test_static_and_contract(self):
        read = painting("static final int hue = 1; static boolean ink(int n) { return hue == n; }",
                        owner="class Art extends Canvas", entry="static")
        self.assertTrue(read()["complete"])
        self.assertTrue(read(members="declared")["complete"])
        with self.assertRaises(ValueError):
            read(contract=dict(loops="structured", members="nonvirtual"))
        for options in (dict(loops="basic"), dict(integers="wide"), dict(providers=[]),
                        dict(parents=[], projection="constants", providers=[])):
            with self.assertRaises(ValueError):
                read(**options)


if __name__ == "__main__":
    unittest.main()
