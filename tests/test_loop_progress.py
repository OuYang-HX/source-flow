from copy import deepcopy
from itertools import product
from unittest import TestCase

from jstring import Inspector, Request, loop_progress as progress
from jstring.decision_errors import Unsupported
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record

FACT,QUEUE = "loop_progress","loop-progress"
SOURCE = ("def draw(n: int):\n    if n > 3: return\n    i = 0\n"
          "    while i < n:\n        mark()\n        i = i + 1\n")


def question(src=SOURCE,model="inputLimit",high=5):
    a = src.index("while ")
    options = dict(model=model,minParameter=0,maxParameter=high)
    if model=="inputLimit":
        options["maximum"] = 3
    if model=="operation":
        options["operation"] = "mark"
    return Request("Ink.py",a,len(src.rstrip()),FACT,options)


def ask(src=SOURCE,model="inputLimit",high=5):
    request = question(src,model,high)
    return Inspector({"Ink.py":src}).decide(request).answer["facts"][FACT]


def page(src=SOURCE):
    item = record("Ink.py",src,src[src.index("while "):].rstrip())
    return review(None,{"Ink.py":src.encode()},[item],whole_match=True,
                  facts=FACT,contract=dict(model="inputLimit",minParameter=0,maxParameter=5,maximum=3))


class LoopProgress(TestCase):
    def test_admitted_input_influence_is_not_an_absolute_budget(self):
        self.assertEqual(ask()["counts"],[0,1,2,3,-2,-2])
        self.assertFalse(select(page(),QUEUE)[0])
        self.assertTrue(select(page(SOURCE.replace("> 3","> 4")),QUEUE)[0])
        same = ask(SOURCE.replace("i < n","i < 12"))
        self.assertEqual(same["counts"],[12,12,12,12,-2,-2])
        self.assertFalse(same["varies"])
        self.assertEqual(same["comparison"],"absent")

    def test_cyclic_writes_and_distinct_questions(self):
        src = SOURCE.replace("i < n","i != n").replace("i + 1","3 - i")
        self.assertEqual(ask(src,"recurrence")["counts"],[0,-1,-1,1,-2,-2])
        self.assertEqual(ask(src,"bodyUpdate")["comparison"],"present")
        self.assertEqual(ask(src,"operation")["comparison"],"present")
        self.assertEqual(ask(src.replace("mark()","shade()"),"operation")["comparison"],"absent")
        unwritten = src.split("        i = 3")[0]
        self.assertEqual(ask(unwritten,"bodyUpdate")["comparison"],"absent")
        self.assertEqual(ask(unwritten,"recurrence")["comparison"],"present")

    def test_rejects_lossy_endpoints_effects_and_wide_domains(self):
        for src in (SOURCE.replace("i + 1","i - 1"),SOURCE.replace("i + 1","i * 2"),
                    SOURCE.replace("mark()","i = 2"),SOURCE.replace("mark()","mark(i)"),
                    SOURCE.replace("i + 1","unknown(i)"),SOURCE.replace("i < n","i != n").replace("i + 1","i + 2"),
                    SOURCE.replace("i < n","i <= 32767"),SOURCE.replace("i = 0","i = n + 32767")):
            self.assertEqual(ask(src)["comparison"],"unknown")
            self.assertTrue(select(page(src),QUEUE)[0])
        self.assertEqual(ask(high=256)["status"],"exhausted")

    def test_closed_form_against_small_state_graphs(self):
        for start,stop,op,k,step in product(range(-3,4),range(-3,4),progress._COMPARE,(-1,0,1),range(-3,4)):
            plan = dict(start=[0,0,start],test=[op,[0,0,stop]],update=[0,k,step],admission=None)
            seen = set()
            i = start
            while progress._COMPARE[op](i,stop) and i not in seen and abs(i)<32:
                seen.add(i)
                i = k*i+step
            if abs(i)>=32:
                with self.assertRaises(Unsupported):
                    progress._iterations(plan,0)
            else:
                self.assertEqual(progress._iterations(plan,0),-1 if i in seen else len(seen))

    def test_bad_replay_proof(self):
        baseline = page()
        for edit in (lambda f:f["counts"].__setitem__(0,False),lambda f:f.update(reached=False),
                     lambda f:f["plan"].update(update=[0,1,0]),lambda f:f["plan"].update(admission=[]),
                     lambda f:f["plan"]["write"].update(file="Other.py"),
                     lambda f:f["plan"]["start"].__setitem__(2,True),lambda f:f.update(maximum=True)):
            report = deepcopy(baseline)
            edit(report["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(report,QUEUE)[0])
