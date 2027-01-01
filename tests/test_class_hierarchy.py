"""Class scopes, virtual dispatch, graph budgets and fail-closed queues."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, class_hierarchy
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record

FACT, QUEUE = "class_hierarchy", "class-hierarchy"
PICK = "class Pick : public Root { public: ~Pick() {} }"
BASE = "struct Root { virtual ~Root() = default; virtual void shade(); };\n"
TEXT = BASE+PICK+";\nstruct Child : Pick {};"


def ask(src, selected, model="destructorAccess", file="Sheet.cpp", **options):
    start = src.encode().index(selected.encode())
    req = Request(file,start,start+len(selected.encode()),FACT,dict(model=model,**options))
    return Inspector({file:src}).decide(req).answer["facts"][FACT]


def page(src=TEXT, selected=PICK, model="virtualDestructor", file="Sheet.cpp", **options):
    return review(None,{file:src.encode()},[record(file,src,selected)],whole_match=True,
                  facts=FACT,contract=dict(model=model,**options))


class Graph(TestCase):
    def test_effective_destructor_with_and_without_explicit_keyword(self):
        for decl in (PICK,PICK.replace("~Pick() {}",""),PICK.replace("() {}","() override = default;")):
            src = TEXT.replace(PICK,decl)
            for model in ("virtualDestructor","parentDestructor","destructorAccess"):
                fact = ask(src,decl,model)
                self.assertTrue(fact["virtualDestructor"])
                self.assertEqual((fact["comparison"],fact["children"],fact["depth"]),("absent",1,1))
                self.assertFalse(select(page(src,decl,model),QUEUE)[0])
        self.assertTrue(select(page(TEXT.replace("virtual ~Root() = default;","")),QUEUE)[0])

    def test_abstract_obligations_and_repeated_ancestor(self):
        decl = "class Tile : public Line, public Colour {}"
        prefix = ("struct Edge { virtual void trace() = 0; }; struct Line : Edge { %s };"
                  "struct Colour {}; ")
        for body, count in (("",1),("void trace() override {}",2),("void trace();",2)):
            f = ask(prefix%body+decl+";",decl,"concreteBases")
            self.assertEqual(f["concreteBases"],count)
        broken = (prefix%""+decl+";").replace("Colour {}","Colour : Edge {}",1)
        self.assertEqual(ask(broken,decl,"concreteBases")["comparison"],"unknown")

    def test_access_policy_kept_separate(self):
        for body, expected in (("virtual ~Dot();","private"),("virtual void f();","public-nonvirtual"),
            ("protected: virtual ~Dot() {}","protected-virtual"),
            ("virtual void f(); protected: ~Dot() {}","none"),("void f();","none")):
            decl = "class Dot { "+body+" }"
            self.assertEqual(ask(decl+";",decl)["diagnostic"],expected)
        decl = "class Dot final { virtual void f(); }"
        self.assertEqual(ask(decl+";",decl)["diagnostic"],"none")
        self.assertEqual(ask(decl+";",decl,"virtualDestructor")["comparison"],"present")

    def test_bounds_ambiguity_and_bad_contract(self):
        for src in (PICK+";",BASE+TEXT,TEXT.replace("Root {","Root final {",1),
                    TEXT.replace("void shade();","void shade(int);"),"#define Z Z\n"+TEXT):
            self.assertEqual(ask(src,PICK)["comparison"],"unknown")
            self.assertTrue(select(page(src),QUEUE)[0])
        with patch("jstring.class_hierarchy._NODES",2):
            self.assertEqual(ask(TEXT,PICK)["status"],"exhausted")
        for model, opts in (("depth",{}),("children",{"maximum":True}),("virtualDestructor",{"maximum":1}),
                            ("depth",{"maximum":-1}),("unknown",{})):
            with self.assertRaises(ValueError):
                page(model=model,**opts)

    def test_cross_language_closed_scope(self):
        for file,source,sel in (("Page.py","class A: pass\nclass B(A): pass\n","class B(A): pass"),
                *[("Page."+ext,"class A {}\nclass B extends A {}\n","class B extends A {}")
                  for ext in ("java","js","ts","tsx","ets")]):
            with self.subTest(file=file):
                self.assertEqual(ask(source,sel,"depth",file,maximum=0)["comparison"],"present")
                self.assertFalse(select(page(source,sel,"children",file,maximum=0),QUEUE)[0])
                self.assertEqual(ask(source,sel,file=file)["comparison"],"unknown")
        for text,sel in (("class A: pass\nA = shadow\nclass B(A): pass","class B(A): pass"),
                         ("class A: pass\nclass B(factory()): pass","class B(factory()): pass")):
            self.assertEqual(ask(text,sel,"depth","Page.py",maximum=1)["comparison"],"unknown")

    def test_snapshot_reuse_and_isolation(self):
        inspector = Inspector({"a.cpp":TEXT})
        reqs = []
        for text in (PICK,BASE.rstrip(";\n")):
            lo = TEXT.index(text)
            reqs.append(Request("a.cpp",lo,lo+len(text),FACT,dict(model="virtualDestructor")))
        with patch.object(class_hierarchy,"_build",wraps=class_hierarchy._build) as build:
            answers = [a.answer["facts"][FACT] for a in inspector.decide_many(reqs)]
            self.assertEqual(build.call_count,1)
            answers[0]["classes"][0].clear()
            self.assertTrue(answers[1]["classes"][0]["destructor"]["writtenVirtual"])

    def test_replay_rejects_changed_graph_and_values(self):
        good = page()
        self.assertFalse(select(good,QUEUE)[0])
        for mutate in (lambda f:f.update(selection=True),lambda f:f.update(depth=True),
                lambda f:f.update(virtualDestructor=False),lambda f:f["classes"][1].update(parents=[1]),
                lambda f:f["classes"][1].update(parents=[False]),lambda f:f["classes"][0].update(limited=True),
                lambda f:f["classes"][0]["destructor"].update(writtenVirtual=False),
                lambda f:f["classes"][1]["destructor"].update(form="implicit"),
                lambda f:f["classes"][0]["methods"][0].__setitem__(1,1),
                lambda f:f["classes"][1]["declaration"].update(file="other.cpp")):
            changed = deepcopy(good)
            mutate(changed["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(changed,QUEUE)[0])
