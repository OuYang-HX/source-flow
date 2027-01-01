from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select


PATH = "Scene.java"
FACT = "argument_dependency"
OPTS = dict(entry="sketch", inputs="parameters-and-fields", inputMask=2, outputMask=1,
            storage="fields", writes="local", conditions="definitions")
SRC = """class Scene {
    static int ink=1, paper=2;
    static class Brush {
        int tip;
        Brush(int v) { this.tip=v; }
    }
    static void sketch(int x) {
        Brush a=new Brush(ink);
        Brush b=new Brush(paper);
        draw(b.tip);
    }
}
"""


def request(src=SRC, **kwargs):
    start = src.index("draw(")
    return Request(PATH, start, src.index(";",start), FACT, dict(OPTS,**kwargs))


def fact(src=SRC, **kwargs):
    return Inspector({PATH:src}).decide(request(src,**kwargs)).to_dict()["answer"]["facts"][FACT]


def page(src=SRC, policy=False):
    q = request(src)
    name = "argument_policy" if policy else FACT
    opts = dict(q.contract)
    if policy:
        del opts["inputMask"], opts["outputMask"]
        opts["allow"] = [4]
    point = dict(file=PATH, ruleId="lesson", text=src[q.start:q.end],
                 range=dict(byteOffset=dict(start=q.start,end=q.end)))
    return review(None,{PATH:src.encode()},[point],facts=name,whole_match=True,contract=opts)


class EntryFields(TestCase):
    def test_explicit_boundary_positions_and_input_masks(self):
        f = fact()
        self.assertEqual(f["dependencies"], [4], f)
        self.assertEqual((len(f["parameters"]),len(f["staticFields"])), (1,2))
        self.assertEqual(f["nodes"][0]["valueWrites"][0]["kind"], "construction")
        self.assertFalse(select(page(), "argument-dependency")[0])
        self.assertFalse(select(page(policy=True), "argument-policy")[0])
        q = request()
        queries = [replace(q,contract=dict(OPTS,inputMask=m)) for m in (1,2,4,8)]
        answers = Inspector({PATH:SRC}).decide_many(queries)
        self.assertEqual([r.answer["facts"][FACT]["comparison"] for r in answers],
                         ["absent","absent","present","unknown"])

    def test_formal_shadowing_named_and_qualified_reads(self):
        self.assertEqual(fact(SRC.replace("b.tip", "ink"))["dependencies"], [2])
        self.assertEqual(fact(SRC.replace("b.tip", "Scene.paper"))["dependencies"], [4])
        shadow = SRC.replace("int x", "int ink").replace("b.tip", "ink")
        self.assertEqual(fact(shadow)["dependencies"], [1])
        self.assertEqual(fact(SRC.replace("b.tip", "a.tip"))["dependencies"], [2])
        nullary = SRC.replace("int x", "")
        self.assertEqual(fact(nullary)["dependencies"], [2])
        self.assertEqual(fact(nullary)["comparison"], "present")

    def test_ordinary_allocation_without_the_class_input_option(self):
        src = SRC.replace("new Brush(ink)", "new Brush(x)").replace("new Brush(paper)", "new Brush(0)")
        opts = dict(OPTS,inputMask=1)
        del opts["inputs"]
        q = replace(request(src),contract=opts)
        view = Inspector({PATH:src})
        self.assertEqual(view.decide(q).answer["facts"][FACT]["dependencies"], [0])
        self.assertEqual(fact(src.replace("draw(b.tip)", "draw(a.tip)"))["dependencies"], [1])

    def test_reject_updates_and_unproved_constructors(self):
        for old, new in (("static int","static volatile int"),("static int","static final int"),
                         ("draw(", "ink++;draw("), ("draw(", "Scene.paper=x;draw("),
                         ("this.tip=v;", "if (v>0) this.tip=v;"), ("this.tip=v;", "use(v);this.tip=v;"),
                         ("this.tip=v;", "this.tip=v+1;"), ("this.tip=v;", "v=v;"),
                         ("int tip;", "int tip; Brush(){ }"),
                         ("Brush(ink)", "Brush(get())")):
            src = SRC.replace(old,new)
            self.assertEqual(fact(src)["comparison"],"unknown",new)
        bad = Inspector({PATH:SRC}).decide(request(inputs=True)).to_dict()
        self.assertEqual(bad["reason"],"invalid_input")

    def test_recheck_field_scope_and_initializer_before_deferral(self):
        data = page()
        for edit in (lambda f,w: f["staticFields"].reverse(), lambda f,w: f.pop("inputOwner"),
                     lambda f,w: w.pop("source"), lambda f,w: w.update(input=w["store"]),
                     lambda f,w: w.update(constructor=f["entry"])):
            other = deepcopy(data)
            f = other["items"][0]["after"]["facts"][FACT]
            edit(f,f["nodes"][0]["valueWrites"][0])
            self.assertTrue(select(other, "argument-dependency")[0])
