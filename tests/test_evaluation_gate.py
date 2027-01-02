"""A Boolean expression can keep its truth table while changing the evaluated operands."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_evaluation_gate_queue import FACT, QUEUE, POLICY, PATH, paint, pair
from tests.test_review_contract import record


def example(src,term,ext="py",**options):
    path = "panel."+ext
    return review(None,{path:src.encode()},[record(path,src,term)],whole_match=True,
                  facts=FACT,contract=dict(POLICY,**options))


def fact(page):
    return page["items"][0]["after"]["facts"][FACT]


class GateWitnesses(TestCase):
    def test_first_missing_and_unexpected_read(self):
        page = pair("ready or probe(ink)")
        f = fact(page)
        self.assertEqual((f["extra"],f["missed"],f["rows"]),(2,2,4))
        self.assertEqual(f["firstExtra"],[False,False])
        self.assertEqual(f["firstMissed"],[True,False])
        info = json.loads(context_json(page,queue=QUEUE))["items"][0]["after"]["facts"][FACT]
        self.assertEqual(info["different"],4)
        self.assertNotIn("probe",str(info))

    def test_python_conditional_evaluates_its_middle_first(self):
        page = example(paint("probe(ink) if ready else False"),"probe(ink)")
        self.assertEqual(fact(page)["comparison"],"absent",fact(page)["reasons"])
        self.assertFalse(select(page,QUEUE)[0])
        inverse = example(paint("False if ready else probe(ink)"),"probe(ink)")
        self.assertEqual(fact(inverse)["different"],4)

    def test_eager_comparison_and_left_operand(self):
        for expr in ("ready == probe(ink)","probe(ink) and ready"):
            page = example(paint(expr),"probe(ink)")
            self.assertEqual(fact(page)["reached"],4)
            self.assertEqual(fact(page)["different"],2)

    def test_qualified_ternary_and_structural_evidence(self):
        src = "class Board { static boolean draw(boolean a,boolean b){return a ? canvas.test(b) : b;} }"
        page = example(src,"canvas.test(b)","java",receiver="qualified")
        self.assertFalse(select(page,QUEUE)[0])
        for change in ("read","index","operator","declaration"):
            copy = deepcopy(page)
            f = fact(copy)
            test = f["gates"][0]
            if change=="read":
                test["reads"][0]["byteOffset"] = f["site"]["byteOffset"]
            elif change=="index":
                test["reads"][0]["index"] = False
            elif change=="operator":
                test["test"] = ["constant",True]
            else:
                f["declarations"] = []
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(copy,QUEUE)[0],change)

    def test_unevaluated_opaque_suffix_is_irrelevant(self):
        page = example(paint("ready and (probe(ink) or other(ink))"),"probe(ink)")
        self.assertFalse(select(page,QUEUE)[0])
        for expr in ("other(ink) or probe(ink)","ready and probe(other(ink))"):
            term = expr[expr.index("probe"):]
            unsupported = example(paint(expr),term)
            self.assertEqual(fact(unsupported)["comparison"],"unknown")

    def test_contract_rejects_ambiguous_operators(self):
        src = paint("ready and ink")
        start = src.rindex("ink")
        for bad in (["input",False],["input",16],["constant",1],["or",["input",0]]):
            req = Request(PATH,start,start+3,FACT,dict(POLICY,expected=bad))
            self.assertEqual(Inspector({PATH:src}).decide(req).reason.value,"invalid_input")
