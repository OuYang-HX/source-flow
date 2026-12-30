"""Reference identity and budget checks on inert Java text."""
from copy import deepcopy
import unittest

from evaluation.quality import object_paths as oracle
from jstring import Inspector
from jstring.object_paths import describe
from jstring.structure import enclosing


FILE = "Sketch.java"
INK = "class Ink {}"
START = "Ink red=new Ink(),blue=new Ink();"
SITE = "observe()"


def _scene(body, *, params="", methods="", tail="", ink=INK, **files):
    source = (f"class Sketch {{static void observe(){{}} {methods}"
              f" static void draw({params}){{{body} {SITE}; {tail}}}}}")
    return {FILE: source, "Ink.java": ink, **{f"{name}.java": text for name, text in files.items()}}


def _at(view, source, offset=None):
    start = offset if offset is not None else source.rindex(SITE)
    node = view.evaluator.exact_node(FILE, start, start + len(SITE))
    return describe(view._ensure_flow(), FILE, node, view._unit(enclosing(node), "java"))


def _check(body, **kw):
    sources = _scene(body, **kw)
    return _at(Inspector(sources), sources[FILE])


def _relation(report, first="a", second="b"):
    ids = {v["id"] for v in report["variables"] if v["name"] in {first, second}}
    return next(p["relation"] for p in report["pairs"] if {p["left"], p["right"]} == ids)


class TestObjectPaths(unittest.TestCase):
    def known(self, fact, expected):
        self.assertIs(fact["complete"], True, fact["reasons"])
        self.assertEqual(fact["reasons"], [])
        self.assertTrue(fact["assumptions"])
        self.assertEqual(_relation(fact), expected)

    def unknown(self, fact):
        self.assertIs(fact["complete"], False)
        self.assertTrue(fact["reasons"])
        for key in ("paths", "allocations", "variables", "pairs", "fields", "calls"):
            self.assertEqual(fact[key], [])

    def test_independent_model_and_edit_history(self):
        data = oracle.measure()
        self.assertEqual(data["grades"], {"exact": 92, "protected": 17})
        self.assertEqual(data["historyGrades"], {"exact": 5, "protected": 1})
        self.assertEqual((data["equivalent"], data["unchanged"]), (5, 6))

    def test_verifier_checks_each_reaching_input(self):
        row = oracle.inventory()["rows"][0]
        fact = oracle._query(Inspector(row["sources"]), oracle.FILE, row["span"], oracle.FACT)
        self.assertEqual(oracle.classify(row, fact)[1], "exact")
        for key in ("paths", "allocations", "inputFlags"):
            self.assertEqual(oracle.classify(row, {**fact, key: []})[1], "evidence-mismatch")
        altered = deepcopy(fact)
        altered["paths"][1]["mask"] = altered["paths"][0]["mask"]
        self.assertEqual(oracle.classify(row, altered)[1], "evidence-mismatch")

    def test_order_and_aliasing_through_bare_fields(self):
        holder = ("class Holder { Ink pen=new Ink(); final Ink old=pen; "
                  "Holder(Ink initial){ pen=initial; } void replace(Ink value){pen=value;} }")
        body = START + "Holder h=new Holder(red), k=h; Ink a=k.pen; h.replace(blue); Ink b=h.pen;"
        fact = _check(body, Holder=holder)
        self.known(fact, "distinct")
        self.assertEqual(_relation(fact, "b", "blue"), "must")
        self.assertEqual(_relation(fact, "a", "red"), "must")
        self.assertEqual({f["kind"] for f in fact["fields"]}, {"write", "read"})
        self.known(_check(body.replace("a=k.pen", "a=h.old").replace("b=h.pen", "b=k.old"),
                          Holder=holder), "must")

    def test_local_rebind_and_field_assignment_are_separate(self):
        code = ("class Box { Ink mark=new Ink(); void use(Ink mark){mark=new Ink();} "
                "void put(Ink mark){this.mark=mark;} }")
        body = START + "Box box=new Box(); Ink a=box.mark; box.use(red); Ink b=box.mark;"
        self.known(_check(body, Box=code), "must")
        self.known(_check(body.replace("box.use", "box.put"), Box=code), "distinct")

    def test_conditional_field_correlations(self):
        holder = "class Holder { boolean enabled; Ink item=new Ink(); }"
        body = (START + "Holder h=new Holder(); h.enabled=flag; h.item=flag?red:blue; "
                "Ink a=h.item,b=h.enabled?blue:red;")
        fact = _check(body, params="boolean flag", Holder=holder)
        self.known(fact, "distinct")
        self.assertEqual(len(fact["paths"]), 2)
        observed = [v["objects"] for v in fact["variables"] if v["name"] in {"a", "b"}]
        self.assertEqual(observed[0], observed[1])
        self.assertEqual(len(observed[0]), 2)

    def test_exact_instance_cannot_override_the_static_signature(self):
        ink = "class Ink { boolean equals(Ink shade){return true;} }"
        result = "Ink a=red.equals(blue)?red:blue, b=red;"
        self.known(_check(START + result, ink=ink), "must")
        for wide, call in (("blue", "red.equals(wider)"), ("red", "wider.equals(blue)")):
            body = START + f"Object wider={wide};" + result.replace("red.equals(blue)", call)
            self.unknown(_check(body, ink=ink))

    def test_allocation_contexts_and_declaration_positions(self):
        box = "class Box { Ink shade=new Ink(); }"
        fact = _check("Ink a=make().shade,b=make().shade;", Box=box,
                      methods="static Box make(){return new Box();}")
        self.known(fact, "distinct")
        allocations = [a for a in fact["allocations"] if a["file"] == "Box.java"]
        self.assertEqual(len(allocations), 2)
        self.assertEqual(allocations[0]["byteOffset"], allocations[1]["byteOffset"])
        self.assertNotEqual(allocations[0]["context"], allocations[1]["context"])
        for allocation in allocations:
            self.assertEqual(allocation["declaration"]["file"], "Ink.java")
            self.assertEqual(len(allocation["context"]), 2)

    def test_unreachable_call_does_not_poison_live_predecessors(self):
        body = START + "if(false && other()) return; Ink a=red,b=blue;"
        fact = _check(body, methods="static boolean other(){return other();}", tail="other();")
        self.known(fact, "distinct")
        self.assertEqual(len(fact["paths"]), 1)
        self.unknown(_check(body.replace("false", "active"), params="boolean active",
                            methods="static boolean other(){return other();}"))

    def test_partial_or_unknown_inputs(self):
        body = START + "Ink a=gate?red:input,b=red;"
        fact = _check(body, params="boolean gate,Ink input")
        self.known(fact, "unknown")
        self.assertEqual(_relation(fact, "red", "blue"), "distinct")
        self.unknown(_check("Ink a=arg,b=arg; if(a==null)return;", params="Ink arg"))
        self.unknown(_check("Ink a=new Ink(),b=a; unread(a);"))
        self.unknown(_check("Ink a=new Ink(),b=(Ink)a;"))

    def test_no_partial_proof_across_graph_limits(self):
        for count in (5, 6):
            flags = ",".join(f"boolean f{i}" for i in range(count))
            fact = _check(START + "Ink a=red,b=blue;", params=flags)
            if count == 5:
                self.assertEqual(len(fact["paths"]), 32)
            else:
                self.unknown(fact)
        self.known(_check("new Ink();" * 31 + "Ink a=new Ink(),b=a;"), "must")
        self.unknown(_check("new Ink();" * 32 + "Ink a=new Ink(),b=a;"))
        self.unknown(_check("new Tray();" * 8 + "Ink a=new Ink(),b=a;",
                            Tray="class Tray { Ink c,d,e,f,g,h,i,j,k; }"))
        self.assertEqual(len(_check("".join(f"Ink v{i}=new Ink();" for i in range(23)))["pairs"]), 253)
        self.unknown(_check("".join(f"Ink v{i}=new Ink();" for i in range(24))))

    def test_call_depth(self):
        def nested(n):
            chain = "".join(f"static Ink f{i}(Ink t){{return f{i+1}(t);}}" for i in range(1, n))
            return _check(START + "Ink a=f1(red),b=red;",
                          methods=chain + f"static Ink f{n}(Ink t){{return t;}}")
        self.known(nested(5), "must")
        self.unknown(nested(6))

    def test_detached_reports_and_source_identity(self):
        sources = _scene("Bin x=new Bin(); Ink a=x.c,b=x.d;", Bin="class Bin {Ink c=new Ink(), d=c;}")
        old = Inspector(sources)
        code = sources[FILE]
        original = _at(old, code)
        self.known(original, "must")
        saved = deepcopy(original)
        original["allocations"][0]["byteOffset"].clear()
        original["paths"][0]["objects"].clear()
        changed = old.updated({**sources, "Bin.java": "class Bin { Ink c=new Ink(), d=new Ink(); }"})
        self.known(_at(changed, code), "distinct")
        self.assertEqual(_at(old, code), saved)
        self.assertIsNot(old._ensure_flow()._object_path_cache, changed._ensure_flow()._object_path_cache)
        pos = code.rindex(SITE)
        site = old.evaluator.exact_node(FILE, pos, pos + len(SITE))
        other = Inspector(sources)
        self.unknown(describe(other._ensure_flow(), FILE, site, old._unit(enclosing(site), "java")))

    def test_query_cache_limits(self):
        methods = [f"static void draw{i}(){{Ink a=new Ink(),b=a;observe();}}" for i in range(132)]
        code = "class Sketch{static void observe(){}" + "".join(methods) + "}"
        view = Inspector({FILE: code, "Ink.java": INK})
        for method in methods:
            self.known(_at(view, code, code.index(method) + method.index(SITE)), "must")
        cache = view._ensure_flow()._object_path_cache
        self.assertLessEqual(len(cache.reports), 128)
        self.assertLessEqual(len(cache.classes), 64)
        self.assertLessEqual(cache.weight, 8192)
