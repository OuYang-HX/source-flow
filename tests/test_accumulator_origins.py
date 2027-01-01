"""Source order, strong rebinding, local identities and paired comparisons."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request, Reason
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FACT = "argument_sources"
QUERY = dict(boundary="snapshot",selection="argument",returns="text",agreement="expressions",
             storage="accumulators",resolution="direct-names",callerIndex="by-name")
LOCAL = dict(boundary="function",selection="argument",returns="text",storage="accumulators")
SITE = '"".join(b)'
NAME = "Canvas.py"
BASE = """def picture():
    a = ["pigment-A73"]
    b = a
    a.append("quoise")
    a = ["ivory"]
    a.append("ignored")
    draw("".join(b))
    b.append("later")
"""


def ask(src, target=SITE, name=NAME, opts=LOCAL):
    start = src.encode().rindex(target.encode())
    q = Request(name, start,start+len(target.encode()),FACT,opts)
    return Inspector({name:src}).decide(q)


def picture(before=None, after=BASE):
    return review({NAME:before.encode()} if before else None,{NAME:after.encode()},
                  [record(NAME,after,SITE)],before_records=[record(NAME,before,SITE)] if before else None,
                  facts=FACT,captures="X",contract=dict(QUERY),align_text_origins=bool(before))


def graph(p):
    return p["items"][0]["after"]["facts"][FACT]


class AccumulatorOrigins(TestCase):
    def test_rebinding_and_trace(self):
        p=picture()
        f=graph(p)
        self.assertEqual(f["comparison"],"literal-only")
        root=f["nodes"][0]
        self.assertEqual((root["kind"],root["identity"]),("text-join",0))
        self.assertEqual([(e["action"],e["identity"],e["count"]) for e in root["storageEvents"]],
                         [("create",0,1),("alias",0,0),("append",0,1),("create",1,1),("append",1,1)])
        self.assertEqual([edge["definition"]["line"] for edge in root["edges"]],[2,4])
        self.assertFalse(select(p,"argument-agreement")[0])
        for value in ("pigment-A73","quoise","ivory","ignored","later"):
            self.assertNotIn(value, json.dumps(p))
            self.assertNotIn(value, context_json(p).decode())
        for field,val in (("count",0),("identity",True),("action","alias"),("site",None)):
            copy=deepcopy(p)
            graph(copy)["nodes"][0]["storageEvents"][2][field]=val
            self.assertEqual(select(copy,"argument-agreement")[0],copy["items"])

    def test_two_snapshots_and_empty_construction(self):
        for changed,equal in (('a.append("blue")',False),('b.append("quoise")',True)):
            now=BASE.replace('a.append("quoise")',changed)
            p=picture(BASE,now)
            self.assertEqual(p["items"][0]["textDelta"]["comparison"],"equal" if equal else "changed")
            self.assertEqual(bool(select(p,"text-change")[0]),not equal)
        empty = 'def picture():\n    b = []\n    draw("".join(b))\n'
        self.assertFalse(select(picture(empty,empty.replace("[]",'[""]')),"text-change")[0])
        self.assertEqual(graph(picture(after=empty))["nodes"][0]["edges"],[])

    def test_pre_materialized_read_and_value_at_append(self):
        src = """def picture(name):
    a = []
    tone = "sea"
    a.append(tone)
    tone = name
    snap = "".join(a)
    a.append(name)
    draw(snap)
"""
        fact=ask(src,"snap").answer["facts"][FACT]
        self.assertEqual(fact["comparison"],"literal-only")
        self.assertEqual(fact["storage"],"accumulators")

    def test_java_standard_builder_and_alias_through_caller(self):
        target="b.toString()"
        src="""class Card {
           static void paint(String hue) {
               final StringBuilder b = new StringBuilder("row");
               StringBuilder c = b;
               c.append(hue);
               draw(b.toString());
           }
           static void start() { paint("amber"); }
        }"""
        response=ask(src,target,"Card.java",QUERY)
        self.assertEqual(response.reason,Reason.SOLVED)
        self.assertEqual(response.answer["facts"][FACT]["invocations"],1)
        for altered in ("import other.StringBuilder; "+src, src.replace("class Card {",
                        "class Card { static class StringBuilder {}"),
                        src.replace("String hue","Object hue"),
                        src.replace("c.append(hue);","escape(c);"),
                        src.replace('("row")','(8)'),
                        src.replace("c.append(hue);","b = new StringBuilder();")):
            self.assertNotEqual(ask(altered,target,"Card.java",QUERY).reason,Reason.SOLVED)

    def test_unknown_flows(self):
        for insert in ("lend(a)", "if flag: a.append(word)", "b.clear()", "b[0] = name",
                       "a.append(b)", "a.append(read())", "a.append(2)", "shadow = {0:b}"):
            with self.subTest(insert=insert):
                src = BASE.replace("    draw(", "    "+insert+"\n    draw(")
                self.assertEqual(ask(src).reason,Reason.UNSUPPORTED)
                self.assertTrue(select(picture(BASE,src),"text-change")[0])
        for js in ('let x = ["q",,"s"]', 'let x = [content()]', 'let x = []; x.push(123)',
                   'const x = []; x = ["q"]', 'let x = []; Object.freeze(x)'):
            self.assertEqual(ask('function p(){ '+js+'; draw(x.join("")); }',
                                 'x.join("")',"Canvas.js").reason,Reason.UNSUPPORTED)

    def test_budget_and_invalid_usage(self):
        src = BASE.replace("    draw(", '    b.append("a")\n'*34+'    draw(')
        self.assertEqual(ask(src).reason,Reason.EXHAUSTED)
        for opts in (dict(QUERY,storage="other"),dict(QUERY,returns="locals"),dict(QUERY,storage=[1])):
            self.assertEqual(ask(BASE,opts=opts).reason,Reason.INVALID_INPUT)
        opts=dict(LOCAL)
        del opts["storage"]
        self.assertEqual(ask(BASE,opts=opts).reason,Reason.UNSUPPORTED)
