"""Normal exits, including paths on which there is no obligation yet."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, handle_exits
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

OPTIONS = dict(model="release-exit",acquire="issue",release="retire",use="color",branches="zero-tests")
FILE,FACT,QUEUE = "card.py","handle_state","handle-state"
SOURCE = """def finish(v):
    retire(v)
def card(p, q):
    if p == 0:
        return
    x = issue()
    z = x
    y = issue(9228)
    x = y
    if q != 0:
        finish(z)
        return
    retire(z)
"""


def req(text, point="issue()", **changes):
    start = text.encode().rindex(point.encode())
    return Request(FILE,start,start+len(point.encode()),FACT,dict(OPTIONS,**changes))


def page(text):
    return review(None,{FILE:text.encode()},[record(FILE,text,"issue()")],whole_match=True,
                  facts=FACT,contract=OPTIONS)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class Exits(TestCase):
    def test_skipped_released_open_and_detached(self):
        view = Inspector({FILE:SOURCE})
        with patch.object(handle_exits,"_exits",wraps=handle_exits._exits) as compute:
            a,b,c = view.decide_many([req(SOURCE),req(SOURCE,"issue(9228)"),req(SOURCE)])
            self.assertEqual(compute.call_count,1)
        p,r,s = [item.answer["facts"][FACT] for item in (a,b,c)]
        self.assertEqual(p["status"],"solved",p.get("reasons"))
        self.assertEqual((p["reached"],p["matching"],r["matching"]),([2,3],[],[2,3]))
        self.assertEqual([part["selectedHandle"] for part in p["paths"]],[None,0,0])
        self.assertEqual([part["exit"] is None for part in p["paths"]],[False,True,False])
        p["paths"][1]["events"].clear()
        self.assertTrue(s["paths"][1]["events"])
        self.assertTrue(r["paths"][1]["events"])
        self.assertEqual(view.decide(req(SOURCE)).to_dict(),c.to_dict())

    def test_queue_and_lost_before_return(self):
        original = page(SOURCE)
        self.assertFalse(select(original,QUEUE)[0])
        moved = page(SOURCE.replace("finish(z)","finish(x)"))
        self.assertEqual(fact(moved)["matching"],[3])
        self.assertTrue(select(moved,QUEUE)[0])
        self.assertNotIn(b"9228",context_json(moved,queue=QUEUE))
        dropped = page("def card():\n    x = issue()\n    x = issue(1)\n    retire(x)\n")
        self.assertEqual(fact(dropped)["paths"][0]["handles"],["lost","released"])

    def test_no_partial_decisions(self):
        for before,after in (("finish(z)","return z"),("finish(z)","spare(z)"),
                             ("x = y","while q != 0:\n        color(y)"),
                             ("p, q","p, q, issue"),("z = x","retire = x"),
                             ("retire(v)","finish(v)"),("if p == 0:","if q == 0:\n        return\n    if q != 0:")):
            src = SOURCE.replace(before,after)
            result = fact(page(src))
            self.assertEqual(result["status"],"unsupported",src)
            self.assertNotIn("paths",result)
        many = SOURCE.replace("p, q","p, q, a, b, c")
        self.assertEqual(fact(page(many))["status"],"exhausted")

    def test_policy_boundary_and_call_selection(self):
        view = Inspector({FILE:SOURCE})
        for changes in (dict(classify="markers"),dict(branches=None),dict(acquire="retire")):
            self.assertEqual(view.decide(req(SOURCE,**changes)).reason.value,"invalid_input")
        self.assertEqual(view.decide(req(SOURCE,"finish(z)")).reason.value,"unsupported")
        self.assertEqual(view.decide(req(SOURCE,"retire(z)",model="released-use")).reason.value,"unsupported")

    def test_consistent_partitions_and_replayed_release_required(self):
        original = page(SOURCE)
        for edit in (lambda f:f["paths"].pop(),
                     lambda f:f["paths"][0].update(rows=[False,1]),
                     lambda f:f["paths"][1].update(selectedHandle=False),
                     lambda f:f["paths"][1]["events"].pop(),
                     lambda f:f["paths"][1]["tests"][0]["site"]["byteOffset"].update(start=1),
                     lambda f:f["paths"][2]["tests"][1].update(taken=False),
                     lambda f:f["paths"][2].update(exit=f["paths"][0]["exit"]),
                     lambda f:f.update(reached=[2]),
                     lambda f:f.update(matching=[3])):
            changed = deepcopy(original)
            f = fact(changed)
            edit(f)
            # Exercise the structural checks independently of the integrity tag.
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(changed,QUEUE)[0])
