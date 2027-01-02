"""Compare behavior at matched inputs without exposing literal or input values."""
from copy import deepcopy
import json
from itertools import product
from unittest import TestCase

from examples.open_caption import FILE,PANEL as JAVA
from examples.paired_caption import compare
from jstring.review_context import context_json
from jstring.review_plan import review_rules
from jstring.review_queue import select
from jstring.word_delta import _tag
from tests.test_path_text_queue import BOARD,CALL,FACT,OPTIONS,PANEL,QUEUE,SRC,pair,record


def reviewed(a,b,*,options=OPTIONS,src=SRC,call=CALL):
    def snapshot(code):
        return {PANEL:src.encode(),BOARD:("from panel import paint\n"+code+"\n").encode()}
    rows = [record(PANEL,src,call)]
    plan = {"paint":dict(fact=FACT,match=True,contract=options,queue=QUEUE)}
    batch = review_rules(snapshot(a),snapshot(b),rows,plan=plan,before_records=rows)
    return batch["groups"][0]["report"]


def delta(report):
    return report["items"][0]["textDelta"]


BASE = "def draw(x):\n    paint(x)\n"


class WordDelta(TestCase):
    def test_scanner_plan_uses_behavior_even_with_equal_influence(self):
        title = "Labels.badge(title)"
        text = JAVA.decode()
        hit = record(FILE,text,f"Canvas.emit({title})","open-caption")
        hit["metaVariables"]["single"] = {"TITLE":record(FILE,text,title)["metaVariables"]["single"]["X"]}
        data = compare([hit],[hit])
        self.assertEqual((data["rewrite"]["same"],data["reversed"]["changed"],data["gated"]["departed"]),(2,2,1))
        self.assertEqual([f["queued"] for f in data.values()],[False,True,True])

    def test_aligned_domains_include_new_inputs_and_different_predicates(self):
        for target in ('paint(x if day else x)','paint("s" if x=="s" else x)',
                       'paint("" if len(x)==0 else x)','paint(f"{x}")'):
            r = pair("paint(x)",target)
            self.assertFalse(select(r,QUEUE)[0],delta(r))
        r = pair('if x=="r":\n    paint(x)','if x=="s":\n    paint(x)')
        d = delta(r)
        self.assertEqual((d["changed"],d["arrived"],d["departed"]),(0,1,1))
        self.assertTrue(select(r,QUEUE)[0])

    def test_comparing_full_argument_lists_preserves_boundaries(self):
        r = reviewed('def draw():\n    paint("ab","c")','def draw():\n    paint("a","bc")',
                     src='def paint(x,y):\n    canvas.emit(x,y)\n',call='canvas.emit(x,y)')
        self.assertEqual(delta(r)["changed"],1)
        self.assertTrue(select(r,QUEUE)[0])

    def test_all_boolean_output_tables(self):
        def code(arms):
            return 'paint("'+arms[0]+'" if day else "'+arms[1]+'")'
        for a,b in product(product("rs",repeat=2),repeat=2):
            r = pair(code(a),code(b))
            d = delta(r)
            self.assertEqual(d["changed"],sum(x!=y for x,y in zip(a,b,strict=True)))
            self.assertEqual(bool(select(r,QUEUE)[0]),a!=b)

    def test_restricted_alphabet_and_unary_commutation(self):
        for letters,expected in (("a","equal"),("ab","changed"),("b","changed")):
            r = reviewed(BASE.replace("(x)\n",'("a"+x)\n'),BASE.replace("(x)\n",'(x+"a")\n'),
                         options=dict(OPTIONS,letters=letters))
            self.assertEqual(delta(r)["comparison"],expected)
            self.assertEqual(bool(select(r,QUEUE)[0]),expected!="equal")
        r = reviewed(BASE,BASE.replace("paint(x)",'paint(x if x=="z" else x)'),options=dict(OPTIONS,letters="a"))
        self.assertFalse(select(r,QUEUE)[0])

    def test_named_route_edits_and_ambiguous_multiple_calls(self):
        two = BASE+'def second(y):\n    paint(y)\n'
        self.assertEqual(delta(reviewed(BASE,two))["addedPaths"],1)
        self.assertEqual(delta(reviewed(two,BASE))["removedPaths"],1)
        r = reviewed(two,two.replace("paint(y)",'paint("sky")'))
        self.assertEqual((delta(r)["same"],delta(r)["changed"]),(1,1))
        r = reviewed(BASE,BASE+"    paint(x)\n")
        self.assertEqual(delta(r)["comparison"],"unknown")
        self.assertTrue(select(r,QUEUE)[0])

    def test_context_redacts_the_alphabet_and_spelling(self):
        r = pair('paint("violet"+x)','paint("orange"+x)')
        ctx = context_json(r,queue=QUEUE)
        item, = json.loads(ctx)["items"]
        self.assertEqual(item["textDelta"]["first"]["change"],"changed")
        self.assertNotIn("bridge",item["textDelta"])
        for word in ("violet","orange"):
            self.assertNotIn(word,json.dumps(delta(r)))
            self.assertNotIn(word,ctx.decode())

    def test_replay_rejects_invalid_counts_tables_and_role_evidence(self):
        original = pair('paint("a"+x)','paint(f"a{x}")')
        self.assertFalse(select(original,QUEUE)[0])
        for edit in ("counts","labels","owner","weight","link","status","role"):
            r = deepcopy(original)
            d = delta(r)
            item, = r["items"]
            f,g = (item[side]["facts"][FACT] for side in ("before","after"))
            if edit=="counts":
                d["rows"] += 1
                d["same"] += 1
            elif edit=="owner":
                d["bridge"]["owners"][0][0] = "0"*64
            elif edit=="labels":
                d["bridge"]["symbols"][0][2] = 100
            elif edit=="weight":
                d["bridge"]["symbols"][:] = d["bridge"]["symbols"][:1]
            elif edit=="link":
                f["linkTag"] = "0"*64
            elif edit=="status":
                g["comparison"] = "absent"
            else:
                g["variableMasks"] = [0]
            d["pairTag"] = _tag(f,g,d)
            self.assertTrue(select(r,QUEUE)[0],edit)
