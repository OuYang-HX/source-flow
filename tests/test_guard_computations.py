"""A guard constrains the value actually read at the test."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.text_links import tag
from tests.test_linked_guard_review import BOARD, FACT, OPTIONS, PANEL, QUEUE, SRC, page, result


def draw(body,extra=None,opts=OPTIONS):
    before = 'from labels import add\n' if extra else ''
    code = before+"from panel import paint\ndef draw(x,y):\n    "+body.replace("\n","\n    ")+"\n"
    return page({BOARD:code,PANEL:SRC,**(extra or {})},PANEL,"canvas.emit(title)",opts)


class GuardComputations(TestCase):
    def test_test_and_observation_may_see_different_writes(self):
        template = 'key = x\nif key == "gold":\n    {}\n    paint(x)'
        for middle,expected,mask in (('key=y',"absent",1),('x=y',"present",2)):
            r = draw(template.format(middle))
            f = result(r)
            self.assertEqual(f["comparison"],expected,f.get("reasons"))
            self.assertEqual((f["guardMasks"],f["dataMasks"]),([mask],[1]))
            self.assertEqual(bool(select(r,QUEUE)[0]),expected=="present")
        ctx = json.loads(context_json(r,queue=QUEUE))
        proof = ctx["items"][0]["after"]["facts"][FACT]
        self.assertEqual(proof["guardWrites"],[dict(file=BOARD,line=3)])

    def test_local_and_embedded_computations(self):
        for code in ('key = "n"+x\nif len(key) == 1:', 'if "n"+x=="n4":',
                     'key = x+"e"\nif key.startswith("b") and len(key)==2:'):
            with self.subTest(code=code):
                r = draw(code+'\n    paint(x)')
                self.assertEqual(result(r)["comparison"],"absent",result(r).get("reasons"))
                self.assertFalse(select(r,QUEUE)[0])

    def test_only_the_imported_predicate_computation_changes(self):
        for expr,expected in (('"n"+i',"absent"),('"n4"',"present"),("missing(i)","unknown")):
            r = draw('if add(x)=="n4":\n    paint(x)',{"art/labels.py":'def add(i):\n    return '+expr+'\n'})
            self.assertEqual(result(r)["comparison"],expected,result(r).get("reasons"))
            self.assertEqual(bool(select(r,QUEUE)[0]),expected!="absent")

    def test_constant_copy_cannot_pin_an_independent_parameter(self):
        r = draw('key = "rose"\nif key=="rose":\n    paint(x)')
        f = result(r)
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual(f["guardMasks"],[0])

    def test_definitions_and_locations_must_survive_replay(self):
        original = draw('key=x\nif key=="r":\n    paint(x)')
        self.assertFalse(select(original,QUEUE)[0])
        for change in ("outside","different","missing"):
            r = deepcopy(original)
            f = result(r)
            guard = f["guards"]["tests"][0]
            node = f["nodes"][guard["node"]]
            if change=="outside":
                node["site"] = deepcopy(f["guards"]["routes"][0]["call"])
            elif change=="different":
                guard["node"] = 0
            else:
                node["edges"].clear()
            f["linkTag"] = tag(f)
            self.assertTrue(select(r,QUEUE)[0])
