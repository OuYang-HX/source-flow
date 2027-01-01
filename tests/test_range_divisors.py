"""A zero test must use actual reachable values, not their interval hull."""
from copy import deepcopy
from unittest import TestCase
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_guarded_range import ask, FACT
from tests.test_review_contract import record


POLICY = dict(selection="divisor",minParameter=-12,maxParameter=15)
PATH = "Scale.py"


def paint(expr):
    return "def paint(x):\n    emit(7, "+expr+")\n"


class RangeDivisors(TestCase):
    def test_discrete_hole_and_exact_root(self):
        for expr,zero,first in (("24 / (2*x + 1)",0,None),("3 // (6 - 3*x)",1,dict(input=2)),
                                ("x % (x - x)",28,dict(input=-12))):
            with self.subTest(expr=expr):
                f = ask(paint(expr),expr,POLICY,PATH).answer["facts"][FACT]
                self.assertEqual(f["comparison"],"present" if zero else "absent",f.get("reasons"))
                self.assertEqual((f["argumentIndex"],f["zero"],f["firstZero"]),(1,zero,first))

    def test_disjoint_paths_and_a_helper(self):
        src = """class Scale {
            static int step(int x) { return 2 * x - 4; }
            static void plot(int k) { emit(5 / step(k)); }
            static void small(int t) { if (t <= 0) { plot(t); } }
            static void large(int t) { if (t > 0) { plot(t - 1); } }
        }"""
        opt = dict(POLICY,helpers="locals",callers="locals")
        f = ask(src,"5 / step(k)",opt,"Scale.java").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["reached"],f["zero"],f["firstZero"]),(28,1,dict(route=1,input=3)))

    def test_sparse_nonzero_values_over_full_i32(self):
        src = "def plot(x):\n    if x == 0:\n        return\n    emit(2 / x)\n"
        opt = dict(POLICY,minParameter=-(1<<31),maxParameter=(1<<31)-1)
        f = ask(src,"2 / x",opt,PATH).answer["facts"][FACT]
        self.assertEqual((f["comparison"],f["reached"],f["zero"]),("absent",(1<<32)-1,0))

    def test_partial_selection_unsupported_operator_and_unresolved_numerator(self):
        for expr,term in (("12 / x","x"),("1 + x","1 + x"),("opaque(x) / 2","opaque(x) / 2"),
                          ("(x + 2147483647) / 2","(x + 2147483647) / 2")):
            src = paint(expr)
            self.assertEqual(ask(src,term,POLICY,PATH).answer["facts"][FACT]["comparison"],"unknown")
        self.assertEqual(ask(paint("2 / x"),"2 / x",dict(POLICY,minAllowed=1),PATH).reason.value,
                         "invalid_input")

    def test_replay_refuses_zero_or_forged_operator(self):
        expr = "12 / (2*x + 1)"
        src = paint(expr)
        data = review(None,{PATH:src.encode()},[record(PATH,src,expr)],captures="X",
                      facts=FACT,contract=POLICY)
        self.assertFalse(select(data,"guarded-range")[0])
        for change in ("operation","position","zero","first","operand","left"):
            page = deepcopy(data)
            f = page["items"][0]["after"]["facts"][FACT]
            if change=="operation":
                f["operator"] = "-"
            elif change=="position":
                f["operatorSite"] = f["leftSite"]
            elif change=="zero":
                f["zero"] = True
            elif change=="first":
                f["firstZero"] = dict(input=1)
            elif change=="operand":
                f["program"][0]["arguments"][1][2] = ["int",0]
            else:
                f["program"][0]["arguments"][1][1] = ["read",5]
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(page,"guarded-range")[0],change)
