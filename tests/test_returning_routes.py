"""A selected call and its callers may themselves return the result, without executing it."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FILES = {
    "Panel.java":"class Panel { static int show(int t){ return canvas.emit(3,t+1); } }",
    "Band.java":"class Band { static int mix(int t){ if(t<1) return 0; return Panel.show(t+2); } }",
    "Board.java":"class Board { static int draw(int x){ int shade = Band.mix(x); return shade; } }",
}
PATH = "Panel.java"
TERM = "t+1"
BASE = dict(callers="snapshot",receiver="qualified")
OPT = dict(BASE,selection="capture",minParameter=-1,maxParameter=3,minAllowed=0,maxAllowed=6)


def observe(fact,options,term=TERM):
    start = FILES[PATH].index(term)
    query = Request(PATH,start,start+len(term),fact,options)
    return Inspector(FILES).decide(query).answer["facts"][fact]


class ReturningRoutes(TestCase):
    def test_upstream_return_assignment_and_capture(self):
        f = observe("guarded_range",OPT)
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["reached"],f["minimum"],f["maximum"]),(3,4,6))
        self.assertEqual(f["program"][-1]["host"]["kind"],"return")
        self.assertEqual(f["routes"][0][0]["program"][-1]["host"]["kind"],"local")

    def test_joint_and_influence_use_the_original_root(self):
        f = observe("input_influence",dict(BASE,model="integers",domains=[[-1,3]],mask=1,selection="capture"))
        self.assertEqual(f["comparison"],"changes",f.get("reasons"))
        self.assertTrue(f["changesReach"])
        self.assertEqual(f["changeExample"]["beforeInputs"],[1])
        policy = dict(BASE,domains=[[-1,3]],constraints=[
            dict(arguments=[0,1],parameters=[-1],operator="==",constant=3)])
        g = observe("integer_contract",policy,"canvas.emit(3,t+1)")
        self.assertEqual(g["comparison"],"absent",g.get("reasons"))

    def test_return_site_is_checked_in_queue(self):
        row = record(PATH,FILES[PATH],TERM)
        page = review(None,{k:v.encode() for k,v in FILES.items()},[row],whole_match=True,
                      facts="guarded_range",contract=OPT)
        self.assertFalse(select(page,"guarded-range")[0])
        bad = deepcopy(page)
        f = bad["items"][0]["after"]["facts"]["guarded_range"]
        f["program"][-1]["host"]["at"] = f["callSite"]
        f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
        self.assertTrue(select(bad,"guarded-range")[0])
