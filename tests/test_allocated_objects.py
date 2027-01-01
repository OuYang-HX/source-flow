from unittest import TestCase

from jstring import Inspector, Request
from tests.test_indexed_objects import FILE, MARK, sheet
from tests.test_object_paths import _relation

MODE = dict(dispatch="allocated")
BASE = ("class Base { private Ink name; Base(Ink n){ this.name=n; } "
        "public Ink pick(Ink other){ return name; } }")
CHILD = "class Fine extends Base { Fine(Ink n){ super(n); } }"
POINT = "Base x=new Fine(a); Ink l=x.pick(b); Ink r=a;"


def setup(body=POINT, parent=BASE, child=CHILD, **extra):
    return sheet(body, imports="", **{"Base.java": parent, "Fine.java": child, **extra})


def result(files, view=None, mode=MODE):
    start = files[FILE].rindex(MARK)
    req = Request(FILE, start, start + len(MARK), "object_paths", mode)
    return (view or Inspector(files)).decide(req).to_dict()


def fact(files, view=None):
    return result(files, view)["answer"]["facts"]["object_paths"]


class AllocationPaths(TestCase):
    def test_replacing_only_a_parent_does_not_reuse_previous_dispatch(self):
        old = setup()
        new = setup(parent=BASE.replace("return name", "return other"))
        original = Inspector(old)
        before = fact(old, original)
        self.assertTrue(before["complete"], before["reasons"])
        self.assertEqual(_relation(before, "l", "r"), "must")
        updated = original.updated(new)
        after = fact(new, updated)
        self.assertEqual(after, fact(new))
        self.assertEqual(_relation(after, "l", "r"), "distinct")
        self.assertEqual(fact(old, original), before)
        self.assertTrue(any(p["declaration"]["file"] == "Base.java" for p in before["fields"]))
        self.assertTrue(any(p["target"]["file"] == "Fine.java" for p in before["calls"]))
        self.assertTrue(any(p["target"]["file"] == "Base.java" for p in before["calls"]))

    def test_exact_allocation_through_interface_and_overriding(self):
        src = setup(body=POINT.replace("Base x", "Tool x"), parent=BASE.replace("class Base", "class Base implements Tool"),
                    child=CHILD[:-1]+" public Ink pick(Ink p){ return p; } }",
                    **{"Tool.java": "interface Tool { Ink pick(Ink value); }"})
        self.assertEqual(_relation(fact(src), "l", "r"), "distinct")
        self.assertFalse(result(src, mode=None)["answer"]["facts"]["object_paths"]["complete"])
        self.assertEqual(result(src, mode=dict(dispatch="open"))["reason"], "invalid_input")

    def test_recursive_signature_cast_and_ambiguous_storage(self):
        for child in (
            CHILD.replace("super(n)", "this(n)"), CHILD.replace("Base", "Fine"),
            CHILD.replace("Base", "Gone"), CHILD.replace("super(n)", "super((Ink)n)"),
            CHILD.replace("super(n)", "super(n); helper(n)"),
            CHILD[:-1] + " public Ink pick(Ink p){ return this.pick(p); } }",
            CHILD[:-1] + " public Ink pick(){ return new Ink(); } }",
            CHILD[:-1] + " private Ink name; }", CHILD[:-1] + " static Ink item; }",
        ):
            with self.subTest(child=child):
                f = fact(setup(child=child))
                self.assertFalse(f["complete"], child)
                self.assertFalse(f["pairs"] or f["paths"] or f["allocations"])
        self.assertFalse(fact(setup(**{"Other.java": "class Fine {}"}))["complete"])

    def test_inherited_implicit_construction_and_instance_initialization(self):
        src = setup("Fine f=new Fine(); Fine g=new Fine(); Ink l=f.pick(a); Ink r=g.pick(a);",
                    parent=BASE.replace("private Ink name; Base(Ink n){ this.name=n; }", "private Ink name=new Ink();"),
                    child="class Fine extends Base {}")
        f = fact(src)
        self.assertTrue(f["complete"], f["reasons"])
        self.assertEqual(_relation(f, "l", "r"), "distinct")
        ids = [a["context"] for a in f["allocations"] if a["file"] == "Base.java"]
        self.assertEqual(len(ids), 2)
        self.assertNotEqual(*ids)
