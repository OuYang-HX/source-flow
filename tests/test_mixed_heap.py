from unittest import TestCase

from jstring import Inspector, Request
from tests.test_allocated_objects import CHILD, result, setup
from tests.test_indexed_objects import FILE, MARK
from tests.test_object_paths import _relation

MIXED = dict(dispatch="allocated", storage="indexed")
BODY = ("Base[] items=new Base[1]; Base f=new Fine(a); items[0]=f; Base copy=items[0]; "
        "items[0]=new Base(b); Ink l=copy.pick(b); Ink r=a;")


class OneHeap(TestCase):
    def test_polymorphism_and_heap_identity(self):
        files = setup(BODY)
        f = result(files, mode=MIXED)["answer"]["facts"]["object_paths"]
        self.assertTrue(f["complete"], f["reasons"])
        self.assertEqual(_relation(f, "l", "r"), "must")
        self.assertEqual(_relation(f, "copy", "f"), "must")
        self.assertEqual([e["role"] for e in f["accesses"]], ["write", "read", "write"])
        self.assertEqual(len({e["allocation"] for e in f["accesses"]}), 1)

    def test_covariant_array_store_needs_actual_component_type(self):
        for code in (BODY.replace("new Base[1]", "new Fine[1]"),
                     BODY.replace("new Base[1]", "new Base[0]"),
                     BODY.replace("items[0]=f;", "items[0]=null;")):
            f = result(setup(code), mode=MIXED)["answer"]["facts"]["object_paths"]
            self.assertFalse(f["complete"])
            self.assertFalse(f["pairs"] or f["allocations"] or f["accesses"])

    def test_snapshot_and_profiles_are_isolated(self):
        files = setup(BODY)
        start = files[FILE].rindex(MARK)
        variants = [None, dict(dispatch="allocated"), MIXED, dict(storage="indexed"), MIXED]
        reqs = [Request(FILE, start, start+len(MARK), "object_paths", x) for x in variants]
        view = Inspector(files)
        full = [v.to_dict() for v in view.decide_many(reqs)]
        self.assertEqual(full, [Inspector(files).decide(r).to_dict() for r in reqs])
        changed = dict(files, **{"Fine.java": CHILD[:-1] + " public Ink pick(Ink x){ return x; } }"})
        after = view.updated(changed)
        self.assertEqual(result(changed, view=after, mode=MIXED), result(changed, mode=MIXED))
        f = result(changed, view=after, mode=MIXED)["answer"]["facts"]["object_paths"]
        self.assertEqual(_relation(f, "l", "r"), "distinct")
        self.assertEqual(result(files, view=view, mode=MIXED), full[-1])

    def test_invalid_options_early(self):
        for invalid in (dict(storage="indexed", dispatch="guess"), dict(storage=False, dispatch="allocated"),
                        dict(MIXED, other=0)):
            self.assertEqual(result(setup(), mode=invalid)["reason"], "invalid_input")
