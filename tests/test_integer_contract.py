"""Keep correlated integer arguments together through control and PR decisions."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_integer_change import paired
from tests.test_integer_context import change


FACT = "integer_contract"
TERM = "emit(a,b)"
POLICY = dict(domains=[[-1,2],[3,6]],constraints=[
    dict(arguments=[1,0],parameters=[-1,0],operator="==",constant=0),
    dict(arguments=[0,1],parameters=[0,-1],operator="==",constant=0)])


def src(body):
    return "class Palette { static void draw(int x,int y) { "+body+TERM+"; } }"


def ask(body,policy=POLICY):
    text = src(body)
    off = text.index(TERM)
    query = Request("Palette.java",off,off+len(TERM),FACT,policy)
    return Inspector({"Palette.java":text}).decide(query)


class IntegerContract(TestCase):
    def test_permutation_and_correlated_parameter_checks(self):
        f = ask("int a=y; int b=x;").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["total"],f["reached"],f["violations"]),(16,16,16))
        self.assertEqual(f["failedByConstraint"],[16,16])
        self.assertEqual(f["firstViolation"],dict(inputs=[-1,3],arguments=[3,-1],constraints=[0,1]))
        f = ask("int a=x; int b=y;").answer["facts"][FACT]
        self.assertEqual((f["comparison"],f["violations"],f["firstViolation"]),("absent",0,None))

    def test_arbitrary_guards_and_nonlinear_products(self):
        body = "if(x+y==4)return; int a=x*y; int b=y-x;"
        opt = dict(POLICY,constraints=[dict(arguments=[2,-1],operator="<=",constant=5)])
        f = ask(body,opt).answer["facts"][FACT]
        expected = [(x,y) for x,y in product(range(-1,3),range(3,7)) if x+y!=4]
        failures = [(x,y) for x,y in expected if 2*x*y-(y-x)>5]
        self.assertEqual((f["reached"],f["violations"]),(len(expected),len(failures)))
        self.assertEqual(f["firstViolation"]["inputs"],list(failures[0]))

    def test_compressed_outputs_still_check_each_original_tuple(self):
        f = ask("int a=0; int b=5;").answer["facts"][FACT]
        self.assertEqual(f["pieces"],[[0,15,[0,5]]])
        self.assertEqual((f["violations"],f["failedByConstraint"]),(15,[12,12]))

    def test_loop_uses_both_parameters(self):
        body = "int a=0; int b=y; for(int i=0;i<y;i++){a+=x;}"
        f = ask(body).answer["facts"][FACT]
        self.assertEqual(f["failedByConstraint"],[12,0])

    def test_invalid_domains_and_unknown_effects_are_distinct(self):
        body = "int a=x; int b=y;"
        for changes in (dict(domains=[]),dict(domains=[[True,1]]),dict(domains=[[2,1]]),
                        dict(constraints=[]),dict(constraints=[dict(arguments=[0,0],operator="<",constant=1)]),
                        dict(constraints=[dict(arguments=[1,1],operator="**",constant=1)])):
            self.assertEqual(ask(body,dict(POLICY,**changes)).reason.value,"invalid_input")
        self.assertEqual(ask(body,dict(POLICY,domains=[[0,15],[0,16]])).reason.value,"exhausted")
        for code in ("if(y>2)return; "+body, "int a=unknown(y); int b=x;",
                     "int a=2147483647+x; int b=y;"):
            self.assertEqual(ask(code).reason.value,"unsupported")

    def test_compared_values_and_replay_of_every_field(self):
        a = src("int a=x; int b=y;")
        b = src("int a=x; int b=y; if(x==1 && y==5){a=y; b=x;}")
        page = paired(a,b,TERM,FACT,POLICY)
        change0 = change(page,"tuple-change")
        self.assertEqual((change0["different"],change0["same"]),(1,15))
        self.assertEqual(change0["first"],dict(inputs=[1,5],before=[1,5],after=[5,1],change="value"))
        self.assertTrue(select(page,"integer-contract")[0])
        good = paired(a,a,TERM,FACT,POLICY)
        self.assertFalse(select(good,"integer-contract")[0])
        self.assertFalse(select(good,"tuple-change")[0])
        for key,value in (("pieces",[]),("violations",3),("failedByConstraint",[0,3]),
                          ("firstViolation",{}),("total",1)):
            bad = deepcopy(good)
            f = bad["items"][0]["after"]["facts"][FACT]
            f[key] = value
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(bad,"integer-contract")[0])
