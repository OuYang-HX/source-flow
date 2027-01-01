"""Two related executions must share all unselected inputs and the route."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_integer_change import paired


FACT = "input_influence"
BASE = dict(model="integers",domains=[[0,2],[0,2]],mask=1)
WHOLE = dict(BASE,outputMask=1)
CAPTURE = dict(BASE,selection="capture")


def ask(body,term,options=WHOLE):
    src = "class Panel { static void render(int x,int y) { "+body+"; } }"
    start = src.rindex(term)
    request = Request("Panel.java",start,start+len(term),FACT,options)
    return Inspector({"Panel.java":src}).decide(request)


class IntegerInfluence(TestCase):
    def test_correlated_arrivals_and_fixed_context(self):
        term = "emit(x,y)"
        body = "if(x!=y)return; "+term
        f = ask(body,term).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"reach-only",f.get("reasons"))
        self.assertEqual((f["variedContexts"],f["valueContexts"],f["reachContexts"]),(3,0,3))
        self.assertEqual(f["reachWitness"],[0,3])
        self.assertIsNone(f["reachExample"]["after"])
        both = ask(body,term,dict(WHOLE,mask=3,outputMask=3)).answer["facts"][FACT]
        self.assertTrue(both["changesReach"])
        self.assertEqual(both["changeWitness"],[0,4])
        self.assertEqual(both["changeExample"],dict(route=0,beforeInputs=[0,0],afterInputs=[1,1],
                                                    before=[0,0],after=[1,1]))

    def test_exact_capture_and_nonadjacent_survivors(self):
        body = "if(x==1)return; emit(y+x*x-x*x,y-x)"
        f = ask(body,"y+x*x-x*x",CAPTURE).answer["facts"][FACT]
        self.assertEqual((f["argumentIndex"],f["outputMask"],f["comparison"]),(0,1,"reach-only"))
        g = ask(body,"y-x",CAPTURE).answer["facts"][FACT]
        self.assertEqual((g["outputMask"],g["reached"],g["changeWitness"]),(2,6,[0,6]))
        self.assertEqual(g["changeExample"]["after"],[-2])
        self.assertEqual(ask(body,"x*x",CAPTURE).reason.value,"unsupported")

    def test_unknown_unreachable_invalid_and_exhausted_stay_separate(self):
        term = "emit(x,y)"
        for extra in (dict(mask=4),dict(outputMask=0),dict(mask=True),dict(domains=[[0,0],[0,2]]),
                      dict(selection="capture"),dict(callers="snapshot",helpers="locals")):
            self.assertEqual(ask(term,term,dict(WHOLE,**extra)).reason.value,"invalid_input")
        self.assertEqual(ask(term,term,dict(WHOLE,domains=[[0,16],[0,15]])).reason.value,"exhausted")
        self.assertEqual(ask(term,term,dict(WHOLE,outputMask=4)).reason.value,"unsupported")
        self.assertEqual(ask("emit(x,other(y))","emit(x,other(y))").reason.value,"unsupported")
        f = ask("if(x>=0)return; "+term,term).answer["facts"][FACT]
        self.assertEqual((f["comparison"],f["reached"]),("unreachable",0))

    def test_compact_queue_replays_before_setting_stable_aside(self):
        term = "emit(x-x+y,x)"
        text = "class Panel { static void draw(int x,int y){ "+term+"; } }"
        good = paired(text,text,term,FACT,WHOLE)
        self.assertFalse(select(good,"input-influence")[0])
        self.assertFalse(select(paired(None,text,"x-x+y",FACT,CAPTURE),"input-influence")[0])
        other = paired(text,text,term,FACT,dict(WHOLE,outputMask=2))
        self.assertTrue(select(other,"input-influence")[0])
        for field,value in (("rows",0),("reachContexts",42),("valueContexts",1),
                            ("selected",[1]),("outputMask",2),("arity",1),("program",[])):
            bad = deepcopy(good)
            f = bad["items"][0]["after"]["facts"][FACT]
            f[field] = value
            raw = dict(changeWitness=None,reachWitness=None,changeExample=None,reachExample=None)
            raw.update({k:v for k,v in f.items() if k!="evidenceTag"})
            f["evidenceTag"] = digest(raw)
            self.assertTrue(select(bad,"input-influence")[0],field)
