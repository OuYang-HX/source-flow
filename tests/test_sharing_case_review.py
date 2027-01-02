"""Forwarded flags must agree with their bound row during review."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record
from tests.test_sharing_helpers import CALL, FACT, ARGS
from tests.test_object_writes import FACT as WRITE, TERM, LOCAL

PAGE = "art/page.py"
TOOL = "art/tint.py"

DRAW = """from tint import choose
def draw(flag):
    a = [[7]]
    spare = [[8]]
    b = choose(a,spare,flag)
    emit(a,b)
"""
PICK = """def choose(left, right, on):
    if on:
        return right
    return [[94]]
"""


def draw_report(pick=PICK):
    opts = dict(ARGS, helpers="snapshot", branches="booleans")
    return review(None, {PAGE:DRAW.encode(), TOOL:pick.encode()}, [record(PAGE,DRAW,CALL)],
                  whole_match=True, facts=FACT, contract=opts)


def retag(data):
    data["evidenceTag"] = digest({k:v for k,v in data.items() if k != "evidenceTag"})


class GuardedSharingReview(TestCase):
    def test_replay_checks_actual_row_and_decisions(self):
        base = draw_report()
        self.assertFalse(select(base,"object-sharing")[0])
        for edit in (lambda p:p["helperTrace"]["inputs"].update(row=1),
                     lambda p:p["helperTrace"]["inputs"].update(row=True),
                     lambda p:p["helperTrace"]["inputs"].update(mode="zero-tests"),
                     lambda p:p["decisions"][0].update(taken=True),
                     lambda p:p["decisions"][0].update(frame=0),
                     lambda p:p.update(decisions=[])):
            report = deepcopy(base)
            f = report["items"][0]["after"]["facts"][FACT]
            p = f["cases"][0]["proof"]
            edit(p)
            retag(p)
            retag(f)
            self.assertTrue(select(report,"object-sharing")[0])

    def test_unused_arm_and_unrelated_contents_not_serialized(self):
        f = draw_report()["items"][0]["after"]["facts"][FACT]
        for case in f["cases"]:
            self.assertNotIn("ordinal",str(case["proof"]["helperTrace"]))
        changed = draw_report(PICK.replace("return right","return left"))
        self.assertEqual(changed["items"][0]["after"]["facts"][FACT]["matchingRows"], [1])
        page = context_json(changed, queue="object-sharing")
        self.assertIn(b'"witnessRow":1',page)
        self.assertIn(b'"relation":"same"',page)

    def test_sealed_row_and_empty_witness_set(self):
        source = """def edit(row, light, dark):
    if light and not dark:
        row[0] = 8
def paint(sun, shade):
    a = [1]
    seal(a)
    edit(a,sun,shade)
    emit(a)
"""
        for pair, count in (("sun,shade",1), ("shade,shade",0)):
            src = source.replace("a,sun,shade", "a," + pair)
            report = review(None,{PAGE:src.encode()},[record(PAGE,src,TERM)],whole_match=True,
                            facts=WRITE,contract=dict(LOCAL,branches="booleans"))
            self.assertEqual(len(select(report,"object-writes")[0]),count)
            if count:
                payload = context_json(report,queue="object-writes")
                self.assertIn(b'"writeSites":[{',payload)
                self.assertIn(b'"witnessRow":1',payload)

    def test_zero_class_does_not_choose_a_concrete_nonzero_value(self):
        terms = PICK.replace("if on:", "if on == 2:")
        report = review(None,{PAGE:DRAW.encode(), TOOL:terms.encode()},[record(PAGE,DRAW,CALL)],whole_match=True,
                        facts=FACT,contract=dict(ARGS,helpers="snapshot",branches="zero-tests"))
        self.assertEqual(report["items"][0]["after"]["facts"][FACT]["comparison"], "unknown")
        self.assertTrue(select(report,"object-sharing")[0])
