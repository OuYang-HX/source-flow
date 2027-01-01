from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from tests.test_argument_dependency import QUEUE, FACT, fact, review_page
from tests.test_operand_fields import FIELDS
from tests.test_operand_cells import CELLS

BOX = """def sketch(x, y):
    b = {'ink':x, 'bg':y}
    c = b
    c['ink'] = y
    paint(b)
def paint(p):
    draw(p['ink'])
"""
PAD = """def sketch(x, y):
    b = [x, y]
    forward(b)
def forward(q):
    paint(q)
def paint(p):
    draw(p[1])
"""


class Project(TestCase):
    def test_callee_fields_and_multiple_keys(self):
        for code in (BOX, BOX.replace("draw(p['ink'])", "draw(p['ink'] + p['bg'])")):
            f = fact(code, **FIELDS)
            self.assertEqual(f["dependencies"], [2], f)
            self.assertFalse(select(review_page(code, **FIELDS), QUEUE)[0])
        both = BOX.replace("c['ink'] = y", "c['bg'] = y").replace("draw(p['ink'])", "draw(p['ink'] + p['bg'])")
        self.assertEqual(fact(both, **FIELDS)["dependencies"], [3])

    def test_multi_hop_and_site(self):
        f = fact(PAD, **CELLS)
        self.assertEqual(f["dependencies"], [2], f)
        self.assertEqual(f["invocations"], 2)
        self.assertFalse(select(review_page(PAD, **CELLS), QUEUE)[0])
        before = PAD.replace("forward(b)", "forward(b)\n    b[1] = x")
        self.assertEqual(fact(before, **CELLS)["dependencies"], [2])
        for bad in ("touch(p)", "p[1] = 0", "p = [0, 0]", "alias = p\n    alias[1]=0"):
            self.assertEqual(fact(PAD.replace("draw(", bad+"\n    draw("), **CELLS)["comparison"], "unknown", bad)
        self.assertEqual(fact(PAD, entry="paint", **CELLS)["comparison"], "unknown")
        self.assertEqual(fact(PAD.replace("[1]", "[2]"), **CELLS)["comparison"], "unknown")

    def test_no_silent_merge_or_cross_scope(self):
        src = PAD.replace("forward(b)", "forward(b)\n    forward(b)")
        self.assertEqual(fact(src, **CELLS)["comparison"], "unknown")
        src = BOX.replace("    draw", "    other(p)\n    draw")
        self.assertEqual(fact(src, **FIELDS)["comparison"], "unknown")
        self.assertEqual(fact(BOX.replace("paint(b)", "paint(make(b))"), **FIELDS)["comparison"], "unknown")

    def test_all_invocations_are_required(self):
        src = """def sketch(x, y):
    left(x)
    right(y)
def left(m):
    b = [m]
    paint(b)
def right(n):
    a = [n]
    paint(a)
def paint(p):
    draw(p[0])
"""
        f = fact(src, **CELLS)
        self.assertEqual(f["dependencies"], [3], f)
        self.assertEqual(len(f["nodes"][0]["edges"]), 2)
        clean = src.replace("left(x)", "left(y)")
        self.assertFalse(select(review_page(clean, **CELLS), QUEUE)[0])
        changed = clean.replace("a = [n]", "a = factory(n)")
        self.assertEqual(fact(changed, **CELLS)["comparison"], "unknown")

    def test_named_native_storage_types(self):
        for path, src, arg, option in (
            ("p.rs", "fn sketch(x:i32,y:i32){let a=[x,y];paint(a);} fn paint(p:[i32;2]){draw(p[1]);}",
             "draw(p[1])", CELLS),
            ("p.go", "package p\nfunc sketch(x int,y int){a:=[]int{x,y};paint(a)}\nfunc paint(p []int){draw(p[1])}",
             "draw(p[1])", CELLS),
            ("p.go", 'package p\nfunc sketch(x int,y int){a:=map[string]int{"ink":y};paint(a)}\n'
             'func paint(p map[string]int){draw(p["ink"])}', 'draw(p["ink"])', FIELDS),
        ):
            i = src.index(arg)
            req = Request(path, i, i+len(arg), FACT, dict(entry="sketch", inputMask=1, **option))
            f = Inspector({path: src}).decide(req).to_dict()["answer"]["facts"][FACT]
            self.assertEqual(f["dependencies"], [2], f)

    def test_modified_graph(self):
        for code, options, key in ((PAD, CELLS, "elementIndex"), (BOX, FIELDS, "member")):
            page = review_page(code, **options)
            for k in (key, "formal", "component"):
                copy = deepcopy(page)
                f = copy["items"][0]["after"]["facts"][FACT]
                f["nodes"][0].pop(k)
                self.assertTrue(select(copy, QUEUE)[0])
