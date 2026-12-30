"""Java field identity uses the static type at each read or write."""
import unittest

from jstring import Inspector

FILE = "Paper.java"
BASE = """// 填色
class Color { int width() { return 2; } }
class Blue extends Color { int width() { return 4; } }
class Box { int x; Color ink; }
class Tray extends Box { int x; Color ink; }
class Holder { Box child; }
class Sticker extends Box {}
"""
QUERIES = ("state", "inferred_constraints", "receiver_constraints")


def site(body, read, *, classes=BASE, args="Box b", files=None, helpers=""):
    source = (classes + "class Paper { " + helpers + " static int draw(" + args + ") { "
              + body + " return " + read + "; } }")
    start = source.encode().rindex(read.encode())
    view = Inspector({FILE: source, **(files or {})})
    return view, (FILE, start, start + len(read.encode())), source


class FieldSlots(unittest.TestCase):
    def check(self, body, read, expected, **kw):
        view, span, source = site(body, read, **kw)
        first = view.at(*span, facts=",".join(QUERIES))["facts"]
        self.assertEqual(first, view.at(*span, facts=",".join(reversed(QUERIES)))["facts"])
        for key, wanted in zip(QUERIES, expected, strict=True):
            fact = first[key]
            self.assertEqual(fact["complete"], wanted is not None, (key, fact))
            if wanted is None:
                self.assertTrue(fact["reasons"])
                self.assertFalse(fact.get("values") or fact.get("value") is not None)
            elif key == "state":
                self.assertEqual(fact["value"], wanted)
            else:
                self.assertEqual(fact["values"], [wanted])
        return first, source

    def test_write_through_cast_selects_a_different_field(self):
        body = "b.x=2; ((Tray)b).x=4;"
        for read, value in (("b.x", 2), ("((Tray)b).x", 4)):
            results, source = self.check(body, read, [value] * 3)
            for fact in results.values():
                step, = [s for s in fact["evidence"] if s["role"] == "field"]
                at = step["byteOffset"]["start"]
                self.assertEqual(at, source.encode().index(b"int x;", source.encode().index(
                    b"class Box" if value == 2 else b"class Tray")))

    def test_reference_selection_changes_runtime_method(self):
        self.check("b.ink=new Color(); ((Tray)b).ink=new Blue(); Color c=b.ink;",
                   "c.width()", [None, None, 2])

    def test_subclass_root_and_inherited_slot(self):
        for kind, expected in (("Tray", 2), ("Sticker", 4)):
            body = f"{kind} child = new {kind}(); Box parent=child; parent.x=2; child.x=4;"
            self.check(body, "parent.x", [None, expected, expected], args="")

    def test_local_inference_keeps_initializer_type(self):
        self.check("var parent=(Box)t; parent.x=2; t.x=4;", "parent.x", [None, 2, 2], args="Tray t")
        self.check("t.x=2; ((Box)t).x=4; t.x+=1;", "t.x", [None, 3, 3], args="Tray t")

    def test_may_alias_kills_only_the_same_declaration(self):
        self.check("b.x=2; t.x=4;", "b.x", [None, 2, 2], args="Box b, Tray t")
        self.check("b.x=2; t.x=4;", "b.x", [None] * 3, args="Box b, Sticker t")
        self.check("p.child=t; p.child.x=2; t.x=4;", "p.child.x",
                   [None, 2, 2], args="Holder p, Tray t")

    def test_field_type_is_resolved_in_declaring_scope(self):
        files = {"a/Ink.java": "package a; public class Ink { public int x; }",
                 "a/Box.java": "package a; public class Box { public Ink child; }",
                 "b/Ink.java": "package b; public class Ink { public int x; }"}
        self.check("a.Box p=new a.Box(); a.Ink brush=new a.Ink(); p.child=brush; brush.x=2;",
                   "p.child.x", [2]*3, args="", classes="package b;\n", files=files)

    def test_void_helper_selects_by_its_parameter_type(self):
        self.check("b.x=2; paint((Tray)b);", "b.x", [2]*3,
                   helpers="static void paint(Tray s) { s.x=4; }")

    def test_unsupported_field_never_falls_through_to_parent(self):
        for kind in ["volatile", "static", "final"]:
            cls = BASE.replace("extends Box { int x;", f"extends Box {{ {kind} int x;")
            self.check("b.x=2; ((Tray)b).x=4;", "b.x", [None]*3, classes=cls)

    def test_incomplete_index_and_ambiguous_names_stop(self):
        for extra in ["class Tray extends Box { int x; }", "class Tile { int x; "]:
            self.check("b.x=2; ((Tray)b).x=4;", "b.x", [None]*3, files={"Other.java": extra})


if __name__ == "__main__":
    unittest.main()
