from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from tests.test_argument_dependency import fact, review_page, FACT, QUEUE
from tests.test_argument_policy import report

MODE = dict(conditions="outcomes", outputMask=1)
PAIR = """def sketch(x,y):
    if x:
        draw(y)
    else:
        draw(y)
"""
EQUAL = """def sketch(x,y):
    if x:
        shade = 21573
    else:
        shade = 21573
    draw(shade)
"""


class EquivalentObservations(TestCase):
    def test_keep_structural_and_data_contributions(self):
        for program, before, after in ((EQUAL, [1], [0]), (PAIR, [3], [2]),
                                      (PAIR.replace("draw(y)", "draw(x)"), [1], [1]),
                                      (EQUAL.replace("21573", "y"), [3], [2])):
            f = fact(program, **MODE)
            self.assertEqual(f["structuralDependencies"], before)
            self.assertEqual(f["dependencies"], after)
            self.assertEqual(fact(program, conditions="observation", outputMask=1)["dependencies"], before)
        self.assertFalse(select(report(PAIR, allow=[2], conditions="outcomes"), "argument-policy")[0])
        self.assertTrue(select(report(PAIR, allow=[1], conditions="outcomes"), "argument-policy")[0])

    def test_unequal_or_incomplete_diamonds(self):
        for src in (PAIR.replace("draw(y)", "draw(x)", 1),
                    PAIR.replace("draw(y)", "draw(1)", 1),
                    PAIR.replace("draw(y)", "t = 7\n        draw(y)", 1),
                    EQUAL.replace("21573", "21574", 1), EQUAL.replace("21573", "x", 1)):
            self.assertNotEqual(fact(src, **MODE)["comparison"], "absent")
        self.assertEqual(fact(PAIR.replace("if x:", "while x:"), **MODE)["comparison"], "unknown")

    def test_nested_and_paired_returns(self):
        prog = "def sketch(x,y):\n    if x:\n        if y:\n            draw(8)\n        else:\n            draw(8)\n"
        f = fact(prog, **MODE)
        self.assertEqual(f["occurrenceDependencies"], 1)
        self.assertEqual(f["structuralDependencies"], [3])
        src = PAIR.replace("draw(y)", "return y")
        start = src.index("return")
        request = Request("scene.py", start, start+8, FACT, dict(MODE, entry="sketch", inputMask=1, selection="return"))
        data = Inspector({"scene.py": src}).decide(request).to_dict()
        self.assertEqual(data["answer"]["facts"][FACT]["dependencies"], [2])

    def test_cpp_entry_is_not_a_prior_mutation_exemption(self):
        src = "void sketch(int x,int y){touch(y);if(x>0){draw(y);}else{draw(y);}}"
        start = src.index("draw(")
        req = Request("paint.cpp", start, start+7, FACT, dict(MODE, entry="sketch", inputMask=1))
        self.assertEqual(Inspector({"paint.cpp":src}).decide(req).to_dict()["reason"], "unsupported")

    def test_review_validates_reductions_against_original_roots(self):
        for src, edits in (
            (PAIR, [lambda f: f.pop("pairedObservation"), lambda f: f["pairedObservation"].update(guard=True),
                    lambda f: f["pairedObservation"].update(peer=f["site"]),
                    lambda f: f["pairedObservation"].update(blocks=[1,1,2,3])]),
            (EQUAL, [lambda f: f.update(equivalentValues=[]), lambda f: f["equivalentValues"][0].update(node=99),
                     lambda f: f["equivalentValues"][0].update(leaves=[1,1])])):
            data = review_page(src, **MODE)
            self.assertFalse(select(data, QUEUE)[0])
            self.assertNotIn("21573", json.dumps(data))
            for change in edits + [lambda f: f.update(structuralDependencies=[0]),
                                   lambda f: f.update(conditions="observation"),
                                   lambda f: f.update(nativeReadSites=[None])]:
                packet = deepcopy(data)
                change(packet["items"][0]["after"]["facts"][FACT])
                self.assertTrue(select(packet, QUEUE)[0])
