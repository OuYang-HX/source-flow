from copy import deepcopy
from itertools import product
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_argument_relation import PATH, FACT, QUEUE, decide, fact, page

MOD = dict(model="multiaffine",minParameter=-2,maxParameter=3,forms=[[1,-1,0]])


class Multiaffine(TestCase):
    def test_negative_coordinates_and_cross_axis_products(self):
        xyz = list(product(range(-2,4),repeat=3))
        v = [((x+2)*(y-1)*(z+3), x*(z-1) + 2*y) for x,y,z in xyz]
        p = page("(x+2)*(y-1)*(z+3), x*(z-1)+2*y",params="x,y,z")
        f = fact(p,**MOD)
        self.assertEqual(f["numeric"]["ranges"],[[min(c),max(c)] for c in zip(*v)])
        self.assertEqual(f["numeric"]["margins"],[min(a-b for a,b in v)])
        self.assertEqual(fact(p,**dict(MOD,model="linear"))["comparison"],"unknown")

    def test_cancellation_and_projection_across_calls(self):
        helpers = "def tile(a,b):\n    d = a*b\n    return d+2\n"
        p = page("tile(y,x), x*y",params="x,y",helpers=helpers)
        f = fact(p,**MOD)
        self.assertEqual((f["comparison"],f["numeric"]["margins"]),("absent",[2]))
        self.assertLess(f["numeric"]["independentMinimum"],0)
        p = page("(x*y-y*x+3)*x, 3*x",params="x,y")
        self.assertEqual(fact(p,**MOD)["numeric"]["minimumMargin"],0)
        calls = "def red(t,u): paint(t,u)\ndef blue(t,u): paint(u,t)\n"
        p = page("x*y+x, x*(y+1)",params="x,y",calls=calls)
        f = fact(p,**MOD)
        self.assertEqual((f["callerCases"],f["comparison"]),(2,"absent"))

    def test_shared_factor_alias_and_intermediate_outside_model(self):
        for args in ("x*x, y", "(x+y)*(y-1), 2", "x*y*20000-x*y*20000, 0",
                     "x*y/y, x", "x*(x*y), x"):
            f = fact(page(args,params="x,y"),**MOD)
            self.assertEqual((f["comparison"],f["nodes"]),("unknown",[]))
        p = page("x*y, 0",params="x,y",calls="def entry(t): paint(t,t)\n")
        self.assertEqual(fact(p,**MOD)["comparison"],"unknown")
        fixed = dict(MOD,minParameter=3,maxParameter=3)
        self.assertEqual(fact(p,**fixed)["numeric"]["minimumMargin"],9)

    def test_vertex_limit_applies_to_coupled_dimensions_only(self):
        params = "a,b,c,d,e,f,g"
        p = page("a*b*c*d*e*f*g, 1",params=params)
        self.assertEqual(decide(p,**MOD)["reason"],"exhausted")
        p = page("a*b+c+d+e+f+g, a*b",params=params)
        self.assertEqual(fact(p,**MOD)["numeric"]["minimumMargin"],-10)

    def test_queue_redaction_and_changed_bounds(self):
        src,text,a,b = page("x*y+2, x*y",params="x,y")
        row = dict(file=PATH,ruleId="grid",text=text,range=dict(byteOffset=dict(start=a,end=b)))
        for values in (True,False):
            report = review(None,{PATH:src.encode()},[row],whole_match=True,facts=FACT,
                            include_values=values,contract=MOD)
            f = report["items"][0]["after"]["facts"][FACT]
            self.assertEqual("numeric" in f,values)
            self.assertFalse(select(report,QUEUE)[0])
            broken = deepcopy(report)
            g = broken["items"][0]["after"]["facts"][FACT]
            if values:
                g["numeric"]["margins"] = [-1]
            else:
                g["tests"] = [[0]]
            self.assertTrue(select(broken,QUEUE)[0])
