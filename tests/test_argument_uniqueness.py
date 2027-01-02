"""Selected argument equality is conditioned on the entire input row."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_argument_uniqueness_queue import FACT, QUEUE, drawing, pair


SITE = "canvas.ribbon(x,1,y,1,x+y,1)"
POLICY = dict(model="integers", domains=[[-1,1],[-1,1]], positions=[4,2,0], arity=6, receiver="qualified")


def ask(before="", call=SITE, **options):
    src = "class Page { static void draw(int x, int y) {" + before + call + "; } }"
    offset = src.index(call)
    return Inspector({"Page.java":src}).decide(
        Request("Page.java",offset,offset+len(call),FACT,dict(POLICY,**options)))


class ArgumentUniqueness(TestCase):
    def test_three_way_ties_are_one_observation_and_three_pairs(self):
        f = ask().answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["total"],f["reached"],f["collisions"]),(9,9,7))
        self.assertEqual([p["positions"] for p in f["pairCounts"]],[[0,2],[0,4],[2,4]])
        self.assertEqual([p["count"] for p in f["pairCounts"]],[3,3,3])
        self.assertEqual(f["firstCollision"],dict(inputs=[-1,-1],positions=[0,2],value=-1))

    def test_only_reaching_inputs_and_selected_pairs_participate(self):
        f = ask("if (x==y || x==0 || y==0) return;").answer["facts"][FACT]
        self.assertEqual((f["reached"],f["notReached"],f["collisions"],f["firstCollision"]),(2,7,0,None))
        f = ask(call="canvas.ribbon(x,1,x+1,1,x+2,1)").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent")

    def test_constant_outputs_still_count_all_reaching_rows(self):
        f = ask(call="canvas.ribbon(1,2,1,1,1,2)").answer["facts"][FACT]
        self.assertEqual((len(f["pieces"]),f["collisions"]),(1,9))

    def test_contract_arity_domains_and_budget(self):
        for override in (dict(positions=[1]),dict(positions=[1,1]),dict(positions=[0,6]),
                         dict(positions=[True,2]),dict(arity=9),dict(arity=1),dict(domains=[])):
            self.assertEqual(ask(**override).reason.value,"invalid_input")
        self.assertEqual(ask(domains=[[0,16],[0,15]]).reason.value,"exhausted")
        for override in (dict(arity=5),dict(before="if(x>=-1) return;"),
                         dict(call="canvas.ribbon(x,1,y,2,x+2147483647,1)")):
            self.assertEqual(ask(**override).reason.value,"unsupported")

    def test_queue_requires_replayable_data_even_with_a_fresh_tag(self):
        files = drawing("b = x+1")
        original = pair(files,files)
        self.assertFalse(select(original, QUEUE)[0])
        for field,value in (("pieces",[]),("pairCounts",[]),("collisions",1),
                            ("firstCollision",{}),("program",[]),("reached",0)):
            with self.subTest(field=field):
                page = deepcopy(original)
                f = page["items"][0]["before"]["facts"][FACT]
                f[field] = value
                f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
                self.assertTrue(select(page, QUEUE)[0])
