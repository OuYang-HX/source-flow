from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_object_paths import _relation
from tests.test_review_contract import record


FILE, MARK = "Tile.java", "done()"
OPTIONS = dict(storage="indexed")
LIST = "ArrayList<Ink>"
MAP = "HashMap<String,Ink>"
IMPORTS = "import java.util.ArrayList; import java.util.HashMap; import java.util.LinkedList; "
START = "Ink a=new Ink(), b=new Ink(); "


def sheet(body, methods="", imports=IMPORTS, **extra):
    return {FILE: (imports + "class Tile { static void done(){} " + methods
                   + " static void paint(boolean flip){" + START + body + " done(); }}"),
            "Ink.java": "class Ink {}", **extra}


def ask(files, options=OPTIONS):
    lo = files[FILE].rindex(MARK)
    req = Request(FILE, lo, lo + len(MARK), "object_paths", options)
    return Inspector(files).decide(req).to_dict()


def fact(body, *args, **opts):
    result = ask(sheet(body, *args, **opts))
    return result["answer"]["facts"]["object_paths"]


class IndexedObjects(TestCase):
    def test_two_containers_and_shared_reference(self):
        src = (f"{LIST} p=new ArrayList<>(), q=p, s=new ArrayList<>(); "
               "p.add(a); s.add(b); Ink prev=q.set(0,b); Ink x=p.get(0), y=s.get(0);")
        f = fact(src)
        self.assertTrue(f["complete"], f)
        for pair in (("p", "q"), ("a", "prev"), ("x", "y")):
            self.assertEqual(_relation(f, *pair), "must")
        self.assertEqual(_relation(f, "p", "s"), "distinct")
        self.assertEqual([e["role"] for e in f["accesses"]], ["append", "append", "replace", "read", "read"])

    def test_order_of_nested_writes(self):
        f = fact(f'{MAP} p=new {MAP}(), q=p; p.put("blue", a); '
                 'Ink saved = p.put("blue", q.put("blue", b)); Ink last=p.get("blue");')
        self.assertTrue(f["complete"], f)
        self.assertEqual(_relation(f, "saved", "b"), "must")
        self.assertEqual(_relation(f, "last", "a"), "must")
        self.assertNotIn("blue", str(f))

    def test_cross_call_writeback_and_return(self):
        for ty, new, read, store in (
                (LIST, LIST + "()", "get(0)", "p.add(value)"),
                ("Ink[]", "Ink[2]", "[0]", "p[0]=value")):
            accessor = ".get(0)" if read.startswith("g") else "[0]"
            helper = f"static Ink pick({ty} p, Ink value){{ {store}; return p{accessor}; }}"
            body = f"{ty} bag=new {new}; Ink got=pick(bag,a); Ink again=bag{accessor};"
            f = fact(body, helper)
            self.assertTrue(f["complete"], f)
            self.assertEqual((_relation(f, "a", "got"), _relation(f, "a", "again")), ("must", "must"))

    def test_initializer_and_finite_joins(self):
        f = fact("Ink[] p=new Ink[]{a,b}; Ink[] q=p; Ink prev=p[0]; if(flip) q[0]=p[1]; Ink x=p[0];")
        self.assertTrue(f["complete"], f)
        self.assertEqual(_relation(f, "x", "prev"), "may")
        self.assertEqual(_relation(f, "prev", "a"), "must")

    def test_incomplete_storage_and_exhaustion(self):
        for code in ("Ink[] p=new Ink[0]; p[0]=a;",
                     "Ink[] p=new Ink[2]; p[pos()]=a;",
                     "Ink[][] p=new Ink[2][2];",
                     "ArrayList<Ink> p=new ArrayList<Ink>(); p.get(0);",
                     "ArrayList<Ink> p=new ArrayList<Ink>(8);",
                     "ArrayList<Ink> p=new ArrayList<Ink>(); p.add(a); p.remove(0);",
                     f'{MAP} p=new {MAP}(); p.put(title(), b);',
                     f'{MAP} p=new {MAP}(); p.put("a" + "b", a);',
                     "ArrayList<Ink> p=new ArrayList<Ink>(){};"):
            info = fact(code)
            self.assertEqual((info["status"], info["pairs"], info["accesses"]), ("unsupported", [], []), code)
        self.assertEqual(ask(sheet("Ink[] p=new Ink[65];"))["reason"], "exhausted")
        self.assertEqual(ask(sheet(""), {"storage": True})["reason"], "invalid_input")

    def test_unproven_library_and_shadowing(self):
        src = f"{LIST} p=new {LIST}(); p.add(a);"
        for options in (dict(imports=""), dict(imports="import java.util.*;"),
                        {"ArrayList.java": "class ArrayList<T> {}"},
                        {"Shadow.java": "package java.util; public class ArrayList<T> {}"}):
            self.assertFalse(fact(src, **options)["complete"])
        self.assertTrue(fact("java.util.ArrayList<Ink> p=new java.util.ArrayList<Ink>(); p.add(a);",
                             imports="")["complete"])

    def test_default_and_opt_in_reports_are_independent(self):
        files = sheet("Ink[] p=new Ink[1]; p[0]=a; Ink prev=p[0];")
        pos = files[FILE].rindex(MARK)
        view = Inspector(files)
        old = Request(FILE, pos, pos+len(MARK), "object_paths")
        new = Request(FILE, pos, pos+len(MARK), "object_paths", OPTIONS)
        a, b, c = [r.to_dict() for r in view.decide_many([old, new, old])]
        self.assertEqual(a, c)
        self.assertFalse(a["answer"]["facts"]["object_paths"]["complete"])
        self.assertEqual(b["reason"], "solved")
        hit = record(FILE, files[FILE], MARK)
        report = review(None, {k: v.encode() for k, v in files.items()}, [hit], captures="X",
                        facts="object_paths", contract=OPTIONS)
        self.assertIn(b'"indexedAccesses":2', context_json(report))
