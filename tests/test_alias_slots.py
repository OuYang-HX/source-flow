"""Object identities on small, unexecuted Java drawing snippets."""
import unittest

from jstring import Inspector
from jstring.structure import enclosing


class AliasSlotTests(unittest.TestCase):
    def drawing(self, body, *, methods="", subclass="Ink ink;", extra=None):
        source = ("class Ink {} class Canvas { Ink ink; } class Sketch extends Canvas { "
                  + subclass + " } class Studio { " + methods + " Ink render(){ "
                  "Sketch s=new Sketch(); Canvas c=s; Ink a=new Ink(), b=new Ink(); "
                  + body + " return x; } }")
        file = "Studio.java"
        inspector = Inspector({file: source, **(extra or {})})
        node = enclosing(inspector.evaluator.node_at(file, 1, source.index("render") + 1))
        fact = inspector.at(file, *node.byte_range, facts="aliases")["facts"]["aliases"]
        names = [v["name"] for v in fact["variables"]]
        must = {(names[p["left"]], names[p["right"]]) for p in fact["pairs"]
                if p["relation"] == "must"}
        return fact, must

    def test_hidden_fields_and_cast(self):
        fact, must = self.drawing("c.ink=a; s.ink=b; Ink x=((Canvas)s).ink; Ink y=s.ink;")
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(must, {("s", "c"), ("a", "x"), ("b", "y")})

    def test_inherited_field_is_shared(self):
        fact, must = self.drawing("c.ink=a; s.ink=b; Ink x=c.ink;", subclass="")
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(must, {("s", "c"), ("b", "x")})

    def test_summary_write_and_projection(self):
        fact, must = self.drawing(
            "s.ink=b; paint(c,a); Ink x=read(c); Ink y=s.ink;",
            methods="static void paint(Canvas d, Ink i){d.ink=i;} static Ink read(Canvas d){return d.ink;}")
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(must, {("s", "c"), ("a", "x"), ("b", "y")})

    def test_unresolved_read_or_write(self):
        for body in ("c.ink=a; Ink x=s.missing;", "c.ink=a; s.missing=b; Ink x=c.ink;"):
            with self.subTest(body=body):
                fact, must = self.drawing(body)
                self.assertFalse(fact["complete"])
                self.assertFalse(any(right == "x" for _, right in must))

    def test_static_hider_does_not_select_parent(self):
        fact, must = self.drawing("c.ink=a; s.ink=b; Ink x=s.ink;", subclass="static Ink ink;")
        self.assertFalse(fact["complete"])
        self.assertFalse(any(right == "x" for _, right in must))

    def test_over_shared_file_budget_is_conservative(self):
        fact, must = self.drawing("c.ink=a; s.ink=b; Ink x=c.ink;",
                                  extra={f"P{i}.java": f"class P{i} {{}}" for i in range(4097)})
        self.assertFalse(fact["complete"])
        self.assertFalse(any(right == "x" for _, right in must))

    def test_unrelated_files_do_not_use_java_budget(self):
        fact, must = self.drawing("c.ink=a; s.ink=b; Ink x=c.ink;",
                                  extra={f"p{i}.py": "color = 1" for i in range(100)})
        self.assertTrue(fact["complete"], fact)
        self.assertIn(("a", "x"), must)

    def test_unresolved_null_store_in_helper_kills_caller_value(self):
        fact, must = self.drawing(
            "c.ink=a; clear(c); Ink x=c.ink;",
            methods="static Canvas same(Canvas d){return d;} static void clear(Canvas d){same(d).ink=null;}")
        self.assertFalse(fact["complete"])
        self.assertNotIn(("a", "x"), must)
