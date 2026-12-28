"""Source-only fixtures for local storage in native UI routines."""
import unittest

from jstring.inspection import Inspector
from jstring.aliases import AliasIndex
from jstring.direct_calls import DirectCalls


def report(lang, src, index=0):
    file = "ui.rs" if lang == "rust" else "ui." + lang
    inspector = Inspector({file: src + "\n"})
    root = inspector.evaluator.root_of(file)
    if root.has_error:
        raise AssertionError(root)
    item = root.named_child(index)
    return inspector.at(file, *item.byte_range, facts="aliases")["facts"]["aliases"]


def targets(facts):
    return {var["name"]: var["objects"] for var in facts["variables"] if var["visible"]}


class TestNativeAliases(unittest.TestCase):
    def test_pointer_copy_then_rebind(self):
        for lang in ("c", "cpp"):
            with self.subTest(lang=lang):
                facts = report(lang, """int draw() {
                    int width=4, height=6;
                    int *p=&width, *q=p;
                    *q=8;
                    p=&height;
                    (*p)++;
                    return width;
                }""")
                self.assertTrue(facts["complete"], facts)
                self.assertEqual((facts["point"], facts["selectedBlock"]), ("exit", 1))
                self.assertEqual(targets(facts), {"width": [0], "height": [1], "p": [1], "q": [0]})
                self.assertEqual(facts["pairs"], [
                    {"left": 0, "right": 3, "relation": "must"},
                    {"left": 1, "right": 2, "relation": "must"},
                ])
                first, second = facts["mutations"]
                self.assertEqual((first["via"], first["affected"], first["objects"]), (3, [0, 2, 3], [0]))
                self.assertEqual((second["via"], second["affected"], second["objects"]), (2, [1, 2], [1]))
                self.assertEqual(facts["effects"]["writes"], [])
                self.assertTrue(facts["effects"]["returnsOther"])
                self.assertEqual(facts["calls"], [])

    def test_position_and_cached_results(self):
        src = "void draw(){ int width=4; int *p; p=&width; *p=8; int *q=p; *q=6; }\n"
        inspector = Inspector({"ui.c": src})
        points = [src.index("*p;") + 1, src.index("*p=8") + 1, src.index("*q=6") + 1]
        ranges = [(n, n+1) for n in points]
        out = inspector.at_many("ui.c", ranges, facts="aliases")
        unbound, first, second = [v["facts"]["aliases"] for v in out]
        self.assertTrue(unbound["variables"][1]["unknown"])
        self.assertEqual(first["point"], "after-statement")
        self.assertEqual((first["selected"], second["selected"]), (1, 2))
        self.assertEqual(targets(first), {"width": [0], "p": [0]})
        self.assertFalse(first["variables"][2]["visible"])
        self.assertEqual(first["mutations"][0]["affected"], [0, 1])
        self.assertEqual(len(first["mutations"]), 1)
        self.assertEqual(second["mutations"][1]["affected"], [0, 1, 2])
        first["mutations"][0]["affected"].clear()
        again = inspector.at_many("ui.c", ranges, facts="aliases")[1]["facts"]["aliases"]
        self.assertEqual(again["mutations"][0]["affected"], [0, 1])

    def test_cpp_reference_binds_once(self):
        facts = report("cpp", """void draw(){
            int width=4, height=7;
            int &ref=width;
            auto p=&ref;
            auto &r=(*p);
            p=&height;
            ref=9; r+=1;
        }""")
        self.assertTrue(facts["complete"], facts)
        self.assertEqual(targets(facts), {"width": [0], "height": [1], "ref": [0], "p": [1], "r": [0]})
        self.assertEqual([w["affected"] for w in facts["mutations"]], [[0, 2, 4], [0, 2, 4]])

    def test_writes_to_one_field(self):
        for lang, src in [
            ("c", "void draw(){ struct Panel view={0}; struct Panel *p=&view; p->width=8; (*p).height++; }"),
            ("cpp", "void draw(){ Panel view{}; auto &p=view; p.width=8; p.height++; }"),
            ("rust", "fn draw(){let mut view=Panel{width:1,height:2}; let p=&mut view; p.width=8; (*p).height+=1;}"),
        ]:
            with self.subTest(lang=lang):
                facts = report(lang, src)
                self.assertTrue(facts["complete"], facts)
                self.assertEqual(targets(facts), {"view": [0], "p": [0]})
                self.assertEqual([(w["kind"], w["via"], w["affected"]) for w in facts["mutations"]],
                                 [("field", 1, [0, 1]), ("field", 1, [0, 1])])

    def test_explicit_rust_borrows(self):
        facts = report("rust", """fn draw() -> i32 {
            let mut width = 4;
            let mut height = 6;
            let mut p: &mut i32 = &mut width;
            *p += 1;
            p = &mut height;
            *p = 10;
            let read = &width;
            width
        }""")
        self.assertTrue(facts["complete"], facts)
        self.assertEqual(targets(facts), {"width": [0], "height": [1], "p": [1], "read": [0]})
        self.assertEqual([m["affected"] for m in facts["mutations"]], [[0, 2], [1, 2]])
        again = report("rust", "fn draw(){let mut w=8; let p=&mut w; let q=&mut *p; *q=9;}")
        self.assertEqual(again["mutations"][0]["affected"], [0, 1, 2])

    def test_uncertain_identity_is_never_a_definite_pair(self):
        for lang, src in [
            ("c", "void draw(){ int n=1; int *p=&n; p++; }"),
            ("c", "void draw(){ int n=1; int *p=&n; int **q=&p; }"),
            ("c", "void draw(){ int n=1; int *p=&n; p=p+1; }"),
            ("c", "void draw(){ int *p; *p=2; }"),
            ("c", "void draw(int **p){ **p=2; }"),
            ("c", "void draw(){ struct Panel p={0}; int *w=&p.width; }"),
            ("c", "int *draw(){ int n=1; int *p=&n; return p; }"),
            ("cpp", "void draw(){ Panel p{}; auto copy=p; }"),
            ("cpp", "void draw(){ int n=8; int&& r=9; }"),
            ("cpp", "void draw(){ int n=1; {int &r=n; r=2;} }"),
            ("rust", "fn draw(){ let n=1; let p=&raw const n; }"),
            ("rust", "fn draw(){ let mut n=1; let p: *mut i32=&mut n; }"),
            ("rust", "fn draw(){ let mut n=1; let p=&mut n; let q=p; }"),
            ("rust", "fn draw(){ let n=1; let p=&n; *p=2; }"),
            ("rust", "fn draw(){ let n=1; let n=2; }"),
        ]:
            with self.subTest(lang=lang, src=src):
                facts = report(lang, src)
                self.assertFalse(facts["complete"], facts)
                self.assertTrue(facts["reasons"])
                self.assertEqual(facts["pairs"], [])
                self.assertEqual(facts["mutations"], [])
                self.assertTrue(facts["effects"]["returnsUnknown"])

    def test_calls_branches_and_budgets(self):
        for lang, src in [
            ("c", "void draw(){ int n=1; int *p=&n; adjust(p); }"),
            ("cpp", "void draw(){ int n=1; int &r=n; r=measure(); }"),
            ("cpp", "void draw(){ alignas(size()) int width=4; int *p=&width; }"),
            ("rust", "fn draw(){let mut n=1; let p=&mut n; adjust(p);}"),
            ("cpp", "void draw(){ int n=1; if (n) { int &p=n; p=2; } }"),
            ("c", "void draw(){ int n=1; return; n=3; }"),
            ("c", "void draw(){int n=0;" + "n=1;"*65 + "}"),
            ("c", "void draw(){int n=0;" + "".join(f"int *p{i}=&n;" for i in range(24)) + "}"),
        ]:
            with self.subTest(lang=lang, src=src):
                facts = report(lang, src)
                self.assertFalse(facts["complete"], facts)
                self.assertTrue(facts["reasons"])
                self.assertEqual(facts["pairs"], [])

    def test_formal_load_and_store(self):
        for lang, src in [
            ("c", "void copy(int *dst, const int *src){ *dst=*src; }"),
            ("cpp", "void copy(int &dst, const int &src){ dst=src; }"),
            ("rust", "fn copy(dst:&mut i32, src:&i32){ *dst=*src; }"),
        ]:
            with self.subTest(lang=lang):
                facts = report(lang, src)
                self.assertTrue(facts["complete"], facts)
                self.assertEqual(facts["effects"]["reads"], [1])
                self.assertEqual(facts["effects"]["writes"], [0])
                self.assertEqual([obj["parameter"] for obj in facts["objects"]], [0, 1])
                self.assertEqual(facts["pairs"], [{"left": 0, "right": 1, "relation": "may"}])
                self.assertEqual(facts["mutations"][0]["affected"], [0, 1])
        direct = report("c", "void widen(int *w){ *w=8; }")
        self.assertTrue(direct["complete"], direct)
        self.assertEqual((direct["effects"]["reads"], direct["effects"]["writes"]), ([], [0]))

    def test_native_wrapper_maps_calls_and_arguments(self):
        for lang, src in [
            ("c", """void widen(int *w){ *w+=8; }
void resize(int *w){ widen(w); }
void draw(){ int width=2; int *p=&width; resize(p); widen(&width); }"""),
            ("cpp", """void widen(int &w){ w+=8; }
void resize(int &w){ widen(w); }
void draw(){ int width=2; int &p=width; resize(p); widen(width); }"""),
            ("rust", """fn widen(w:&mut i32){ *w+=8; }
fn resize(w:&mut i32){ widen(w); }
fn draw(){ let mut width=2; let p=&mut width; resize(p); widen(&mut width); }"""),
        ]:
            with self.subTest(lang=lang):
                wrapper = report(lang, src, 1)
                self.assertTrue(wrapper["complete"], wrapper)
                self.assertEqual((wrapper["effects"]["reads"], wrapper["effects"]["writes"]), ([0], [0]))
                draw = report(lang, src, 2)
                self.assertTrue(draw["complete"], draw)
                self.assertEqual(draw["effects"]["writes"], [])
                self.assertEqual([c["line"] for c in draw["calls"]], [2, 1])
                first, second = draw["callSites"]
                self.assertEqual([first["target"], second["target"]], [0, 1])
                self.assertEqual(first["inputs"], [{"parameter": 0, "variable": 1, "objects": [0]}])
                self.assertEqual(second["inputs"], [{"parameter": 0, "variable": 0, "objects": [0]}])
                self.assertEqual([s["writtenObjects"] for s in (first, second)], [[0], [0]])
                self.assertEqual(first["resultObjects"], [])
                self.assertEqual([(m["kind"], m["via"], m["affected"]) for m in draw["mutations"]],
                                 [("call", 1, [0, 1]), ("call", 0, [0, 1])])

    def test_rebind_does_not_mutate_the_original_formal(self):
        src = """void adjust(int *first, int *second){ first=second; *first=8; }
void draw(){ int width=2, height=3; adjust(&width, &height); adjust(&width, &width); }"""
        helper = report("c", src)
        self.assertEqual(helper["effects"]["writes"], [1])
        self.assertEqual(helper["pairs"][0]["relation"], "must")
        draw = report("c", src, 1)
        self.assertEqual([e["affected"] for e in draw["mutations"]], [[1], [0]])
        self.assertEqual([s["writtenObjects"] for s in draw["callSites"]], [[1], [0]])
        self.assertEqual(len(draw["calls"]), 1)

    def test_formal_order_and_private_writes(self):
        src = """void assign(int *dst, const int *src){ *dst=*src; }
void resize(int *x, int *y){ assign(y, x); }
void scratch(int *w){ int temp=4; w=&temp; *w=8; }
void draw(){ int width=4, height=8; resize(&width, &height); scratch(&width); }"""
        resized = report("c", src, 1)
        self.assertEqual((resized["effects"]["reads"], resized["effects"]["writes"]), ([0], [1]))
        self.assertEqual(resized["callSites"][0]["inputs"], [
            {"parameter": 0, "variable": 1, "objects": [1]},
            {"parameter": 1, "variable": 0, "objects": [0]},
        ])
        draw = report("c", src, 3)
        self.assertEqual([s["writtenObjects"] for s in draw["callSites"]], [[1], []])
        self.assertEqual([e["affected"] for e in draw["mutations"]], [[1]])

    def test_simple_numeric_arguments(self):
        for lang, src in [
            ("c", "void set(int step,int *w){*w=step;} void draw(){int n=4; set(8,&n);}"),
            ("cpp", "void set(int step,int &w){w=step;} void draw(){auto n=4; set(8,n);}"),
            ("rust", "fn set(step:i32,w:&mut i32)->(){*w=step;} fn draw(){let mut n=4i32; set(8,&mut n);}"),
        ]:
            with self.subTest(lang=lang):
                facts = report(lang, src, 1)
                self.assertTrue(facts["complete"], facts)
                self.assertEqual(facts["callSites"][0]["inputs"],
                                 [{"parameter": 1, "variable": 0, "objects": [0]}])
                self.assertEqual(facts["mutations"][0]["affected"], [0])

    def test_reads_and_call_point_snapshots(self):
        src = """void peek(const int *w){ int current=*w; }
void change(int *w){ peek(w); *w=8; }
"""
        tool = Inspector({"ui.c": src})
        n = src.index("peek(w)")
        first = tool.at("ui.c", n, n+len("peek(w)"), facts="aliases")["facts"]["aliases"]
        self.assertTrue(first["complete"], first)
        self.assertEqual((first["effects"]["reads"], first["effects"]["writes"]), ([0], []))
        self.assertEqual(first["callSites"][0]["writtenObjects"], [])
        self.assertFalse(first["mutations"])
        final = report("c", src, 1)
        self.assertEqual(final["effects"]["writes"], [0])

    def test_native_call_resolution_and_type_boundaries(self):
        for lang, src, i in [
            ("c", "void widen(int **p){ **p=4; }", 0),
            ("c", "void widen(void *p){ }", 0),
            ("c", "void widen(int *p){ *p=8; } void draw(){ float n=1; widen(&n); }", 1),
            ("c", "void widen(int *p){ *p=8; } void draw(){ int n=1; widen(n); }", 1),
            ("c", "void draw(void (*update)(int *)){ int n=2; update(&n); }", 0),
            ("cpp", "void widen(int *w){*w=8;} void draw(){int n=1; Unknown *p=&n; widen(p);}", 1),
            ("cpp", "void widen(int &p){} void widen(float &p){} void draw(){ int n=1; widen(n); }", 2),
            ("cpp", "void widen(const int &p){ p=8; }", 0),
            ("rust", "fn widen(w:&i32){ *w=8; }", 0),
            ("rust", "fn widen(w:*mut i32){ }", 0),
            ("rust", "fn widen<'a>(w:&'a mut i32){ *w=2; }", 0),
            ("rust", "fn draw(){let mut n=2; let p: &'static mut i32=&mut n; *p=3;}", 0),
            ("rust", "fn widen(w:&mut i32){ widen(w); }", 0),
            ("c", "int get(int *p){return *p;} void draw(){int n=2; get(&n);}", 1),
            ("c", "void adjust(int *p){ if(*p){*p=2;} } void draw(){int n=2; adjust(&n);}", 1),
        ]:
            with self.subTest(lang=lang, src=src):
                facts = report(lang, src, i)
                self.assertFalse(facts["complete"], facts)
                self.assertTrue(facts["reasons"])
                self.assertFalse(facts["callSites"])

    def test_cached_expansion_pays_the_same_limits(self):
        src = """void widen(int *w){ *w=8; }
void resize(int *w){ widen(w); }
void draw(){ int n=2; resize(&n); }
"""
        tool = Inspector({"ui.c": src})
        ev = tool.evaluator
        resolver = DirectCalls(ev, unit_for=tool._unit)
        leaf, wrapper, outer = ev.root_of("ui.c").named_children
        for limit in ({"max_depth": 1}, {"max_calls": 1}, {"max_steps": 8}):
            with self.subTest(limit=limit):
                cold = AliasIndex(ev, resolver, tool._unit, **limit)
                warm = AliasIndex(ev, resolver, tool._unit, **limit)
                self.assertTrue(warm.describe("ui.c", leaf)["complete"])
                self.assertTrue(warm.describe("ui.c", wrapper)["complete"])
                self.assertIn(("ui.c", wrapper), warm.native)
                expected = cold.describe("ui.c", outer)
                self.assertFalse(expected["complete"], expected)
                self.assertEqual(warm.describe("ui.c", outer), expected)
