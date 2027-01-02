"""Do not compare one named caller's label with another caller's label."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_plan import review_rules
from jstring.review_queue import select
from jstring.text_routes import _tag
from tests.test_linked_text_imports import drawing, OPTIONS, FACT
from tests.test_linked_text_review import pair
from tests.test_review_contract import record


PANEL = "art/panel.py"
BOARD = "art/board.py"
TERM = "badge(title)"
A = 'def red():\n    view("rose")\n'
B = 'def blue():\n    view("lake")\n'


def scene(body):
    files = drawing("py")
    files[BOARD] = "from panel import paint as view\n"+body
    return files


def delta(left,right):
    return pair(scene(left),scene(right),PANEL,TERM)


class TextRoutes(TestCase):
    def test_reorder_keeps_two_distinct_constant_results(self):
        page = delta(A+B,B+A)
        d = page["items"][0]["textDelta"]
        self.assertEqual((d["comparison"],d["same"],d["alignment"]),("equal",2,"named-routes"))
        self.assertFalse(select(page,"text-change")[0])

    def test_values_swapped_between_callers_cannot_cancel(self):
        page = delta(A+B,B.replace("lake","rose")+A.replace("rose","lake"))
        first = page["items"][0]["textDelta"]
        self.assertEqual((first["different"],first["same"],first["comparison"]),(2,0,"changed"))
        detail = json.loads(context_json(page,queue="text-change"))
        brief = detail["items"][0]["textDelta"]
        self.assertEqual(brief["first"]["after"][0]["file"],BOARD)
        self.assertNotIn("rose",json.dumps(detail))
        self.assertNotIn("routeTag",brief)

    def test_add_remove_and_repeated_names(self):
        cases = [(A,A+B,"added"),(A+B,B,"removed")]
        for a,b,change in cases:
            page = delta(a,b)
            d = page["items"][0]["textDelta"]
            self.assertEqual((d["first"]["change"],d[change],d["same"]),(change,1,1))
            self.assertTrue(select(page,"text-change")[0])
        duplicate = A+'    view("rose")\n'
        self.assertEqual(delta(duplicate,duplicate)["items"][0]["textDelta"]["comparison"],"unknown")

    def test_one_route_may_contain_several_forwarders(self):
        wrapper = 'def show(x):\n    view(x)\n'
        old = wrapper+(A+B).replace("view(","show(")
        page = delta(old,old.replace("rose","rosebud"))
        d = page["items"][0]["textDelta"]
        self.assertEqual((d["different"],d["same"]),(1,1))
        self.assertEqual([s["line"] for s in d["first"]["after"]],[3,5])

    def test_counts_and_link_identities_must_match_the_graph(self):
        good = delta(A+B,B+A)
        for key,value in (("same",1),("beforeCases",1),("alignment","other"),("routeTag",""),("first",{})):
            bad = deepcopy(good)
            bad["items"][0]["textDelta"][key] = value
            self.assertTrue(select(bad,"text-change")[0],key)
        bad = deepcopy(good)
        item = bad["items"][0]
        d = item["textDelta"]
        d.update(beforeCases=1,afterCases=1,same=1)
        d["routeTag"] = _tag(d,item["before"]["facts"][FACT],item["after"]["facts"][FACT])
        self.assertTrue(select(bad,"text-change")[0])

    def test_review_plan_uses_the_same_capture_and_delta(self):
        plan = {"paint":dict(fact=FACT,contract=OPTIONS,capture="X",queue="text-change")}
        row = record(PANEL,scene(A)[PANEL],TERM)
        a,b = ({p:s.encode() for p,s in scene(body).items()} for body in (A+B,B+A))
        report = review_rules(a,b,[row],before_records=[row],plan=plan)["groups"][0]["report"]
        self.assertEqual(report["textAlignment"],"origins")
        self.assertFalse(select(report,"text-change")[0])
        with self.assertRaises(ValueError):
            review_rules(a,b,[row],plan=plan)
