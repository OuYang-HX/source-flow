"""Dispatch reachability and paired PR evidence on small drawing procedures."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.switch_dispatch import bind
from tests.test_review_contract import record


NAME,QUEUE = "switch_dispatch","switch-dispatch"


def page(arms,expr="x",*,params="x",prefix="",prop="crosses",bounds=None):
    path = "Sheet.js"
    site = "switch ("+expr+") {\n"+arms+"\n}"
    src = "function paint("+params+") {\n"+prefix+"\n"+site+"\n}"
    return review(None,{path:src.encode()},[record(path,src,site)],whole_match=True,facts=NAME,
                  contract=dict(property=prop,domains=bounds if bounds is not None else [[0,4]]))


def fact(r):
    return r["items"][0]["after"]["facts"][NAME]


class SwitchDispatch(TestCase):
    def test_early_return_and_holes_from_a_computed_selector(self):
        r = page("case 1: return;\ncase 2: break;","shade%3",prefix="if(x<2){return;} let shade=x+1;",
                 prop="unhandled")
        f = fact(r)
        self.assertEqual((f["total"],f["reached"],f["unhandled"],f["crosses"]),(5,3,1,0))
        self.assertEqual(f["firstUnhandled"],dict(inputs=[2],selector=0))
        self.assertEqual(f["entries"],[1,1])
        self.assertTrue(select(r,QUEUE)[0])
        info = json.loads(context_json(r,queue=QUEUE))["items"][0]["after"]["facts"][NAME]
        self.assertEqual((info["labelLines"],info["property"]),([4,5],"unhandled"))

    def test_mid_default_chains_and_preserves_the_mutated_state(self):
        r = page("case 0: case 1: x+=1; if(x===1) break;\n"
                 "default: if(x!==2) return; x+=3;\ncase 4: return;")
        f = fact(r)
        self.assertEqual((f["entries"],f["visits"]),([1,1,2,1],[0,2,3,3]))
        self.assertEqual((f["unhandled"],f["crosses"]),(0,2))
        self.assertEqual(f["firstCrossing"],dict(inputs=[1],selector=1,entry=1,bodies=[1,2,3]))

    def test_two_parameters_can_reach_the_same_label_with_distinct_guards(self):
        r = page("case 0: if(y===0) break;\ncase 2: return;","x-y",
                 params="x,y",bounds=[[0,1],[0,1]])
        f = fact(r)
        self.assertEqual((f["unhandled"],f["crosses"]),(2,1))
        self.assertEqual(f["firstCrossing"]["inputs"],[1,1])

    def test_empty_and_exhaustive_switches(self):
        self.assertEqual(fact(page("",prop="unhandled"))["unhandled"],5)
        r = page("case 0: break; case 1: return;","x%2",prop="unhandled")
        self.assertFalse(fact(r)["hasDefault"])
        self.assertFalse(select(r,QUEUE)[0])

    def test_no_false_cross_from_infeasible_guard(self):
        r = page("case 0: if (x===0) break;\ndefault: return;")
        self.assertEqual(fact(r)["comparison"],"absent")
        self.assertFalse(select(r,QUEUE)[0])

    def test_opaque_data_nonentry_and_budget(self):
        for r in (page("case 0: return;",prefix="if(x>=0) return;"),
                  page("case 0: return;","tone(x)"),page("case offset: return;"),
                  page("case 1: x=3; case 1: return;"),page("case 1: return; case 2: let x=9;"),
                  page("case 0: x=1/(x-x);"),page("case 0: break;",bounds=[[0,256]])):
            self.assertEqual(fact(r)["comparison"],"unknown")
            self.assertTrue(select(r,QUEUE)[0])
        self.assertEqual(fact(r)["status"],"exhausted")

    def test_contract_and_integrity(self):
        for bad in ([[False,2]],[],[[2,1]],[[0,1,2]]):
            with self.assertRaises(ValueError):
                bind(dict(property="crosses",domains=bad))
        original = page("case 0: x=2; break;\ndefault: return;")
        self.assertFalse(select(original,QUEUE)[0])
        for name in ("transfer","visits","bodies","duplicate","selector"):
            r = deepcopy(original)
            f = fact(r)
            if name=="transfer":
                f["arms"][0]["transfer"] = "stop"
            elif name=="visits":
                f["visits"][0] = True
            elif name=="bodies":
                f["arms"][0]["body"].pop()
            elif name=="duplicate":
                f["arms"][1].update(default=False,labels=[0])
            else:
                f["selector"] = f["parameters"][0]
            del f["evidenceTag"]
            f["evidenceTag"] = digest(f)
            self.assertTrue(select(r,QUEUE)[0],name)
