"""Compressed integer intervals must agree with the separate scalar evaluator."""
from copy import deepcopy
import json
from random import Random
from unittest import TestCase
from unittest.mock import patch

from jstring import loop_intervals as ranges, loop_progress as scalar
from jstring.decision_errors import Unsupported
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_loop_progress import SOURCE, FACT, QUEUE
from tests.test_review_contract import record


def page(source=SOURCE,**overrides):
    options = dict(model="inputLimit",minParameter=-10**9,maxParameter=10**9,summary="ranges",maximum=3)
    options.update(overrides)
    rec = record("Ink.py",source,source[source.index("while "):].rstrip())
    return review(None,{"Ink.py":source.encode()},[rec],whole_match=True,facts=FACT,contract=options)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class Intervals(TestCase):
    def test_two_billion_rows_without_enumeration(self):
        with patch.object(scalar,"_iterations",side_effect=AssertionError):
            report = page()
            answer = fact(report)
            self.assertLessEqual(len(answer["segments"]),9)
            self.assertEqual((answer["highestFinite"],answer["skippedInputs"]),(3,10**9-3))
            self.assertFalse(select(report,QUEUE)[0])
            longer = page(SOURCE.replace("n > 3","n > 500000"))
            self.assertEqual(fact(longer)["highestFinite"],500000)
            self.assertEqual(json.loads(context_json(longer,queue=QUEUE))["queue"]["selected"],1)

    def test_repeat_and_first_rejected_input(self):
        src = SOURCE.replace("i < n","i != n").replace("i + 1","3 - i")
        answer = fact(page(src))
        self.assertEqual(answer["firstRepeatingInput"],-10**9)
        self.assertEqual(answer["highestFinite"],1)
        self.assertEqual(fact(page(src,minParameter=0))["firstRepeatingInput"],1)
        self.assertEqual(fact(page(src,minParameter=4))["skippedInputs"],10**9-3)

    def test_symbolic_counts_match_discrete_runs(self):
        rng = Random(19)
        checked = 0
        for _ in range(4000):
            op = rng.choice(tuple(scalar._COMPARE))
            def line():
                return [rng.randint(-1,1),0,rng.randint(-6,6)]
            rule = dict(start=line(),test=[op,line()],admission=None,write=None,selectedAction=False,
                        update=[rng.randint(-1,1),rng.randint(-1,1),rng.randint(-6,6)])
            if rng.getrandbits(1):
                rule["admission"] = [rng.choice(tuple(scalar._COMPARE)),line()]
            try:
                answer = ranges.solve(rule,"inputLimit",-5,5,3,"c")
            except Unsupported:
                continue
            old = scalar._solve(rule,"inputLimit",-5,5,3)
            direct = old["counts"]
            recovered = []
            for lo,hi,a,b,d in answer["segments"]:
                self.assertEqual(lo,len(recovered)-5)
                recovered.extend((a*i+b)//d for i in range(lo,hi+1))
            self.assertEqual(recovered,direct)
            self.assertEqual(answer["comparison"],old["comparison"])
            self.assertEqual(answer["varies"],old["varies"])
            self.assertEqual(answer["firstRepeatingInput"],direct.index(-1)-5 if -1 in direct else None)
            self.assertEqual(answer["highestFinite"],max((n for n in direct if n>=0),default=None))
            checked += 1
        self.assertGreater(checked,2000)

    def test_bounds_and_nonuniform_termination(self):
        src = SOURCE.replace("    if n > 3: return\n","")
        for unsupported in (src.replace("i < n","i != n").replace("i + 1","i + 2"),
                            src.replace("i + 1","i - 1"),
                            src.replace("i + 1","i + n").replace("i < n","i < 100")):
            self.assertEqual(fact(page(unsupported))["comparison"],"unknown")
        with self.assertRaises(ValueError):
            page(summary="other")
        with self.assertRaises(ValueError):
            page(maxParameter=10**9+1)
        rule = dict(start=[0,0,0],test=["<=",[1,0,0]],update=[0,1,1],admission=None)
        with self.assertRaises(Unsupported):
            ranges.solve(rule,"recurrence",0,32767,None,"cpp")

    def test_incomplete_partition_is_not_a_proof(self):
        ok = page()
        for edit in (lambda f:f.update(firstRepeatingInput=False),lambda f:f.update(skippedInputs=False),
                     lambda f:f["segments"][0].__setitem__(0,False),
                     lambda f:f["segments"].pop(),lambda f:f["segments"][0].__setitem__(4,0),
                     lambda f:f.update(highestFinite=0),lambda f:f.update(counts=[])):
            report = deepcopy(ok)
            edit(fact(report))
            self.assertTrue(select(report,QUEUE)[0])
