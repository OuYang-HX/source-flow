"""Conditional helper returns remain bound to the same invocation on replay."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_choice_words import BASE, BOARD, FACT, PANEL, QUEUE, SRC, page, result


LABELS = "art/captions.py"
CONSTANT = 'return t if t=="r" else "r"'
CHANGE = 'return "r" if t=="r" else "s"'


def view(body,method=CHANGE,more=""):
    helper = "def label(t):\n    "+method.replace("\n","\n    ")+"\n"+more
    board = "from panel import paint\nfrom captions import label\ndef draw(x,y):\n    "
    code = board+body.replace("\n","\n    ")+"\n"
    return page({BOARD:code,PANEL:SRC,LABELS:helper},PANEL,"canvas.emit(title)",BASE)


class ReturnChoices(TestCase):
    def test_two_calls_to_one_declaration_use_distinct_inputs(self):
        body = "paint(label(x)+label(y))"
        fixed = view(body,CONSTANT)
        self.assertFalse(select(fixed,QUEUE)[0])
        r = view(body)
        f = result(r)
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["variableMasks"],f["guardMasks"],f["dataMasks"]),([3],[3],[0]))
        self.assertTrue(select(r,QUEUE)[0])
        info = json.loads(context_json(r,queue=QUEUE))["items"][0]["after"]["facts"][FACT]
        self.assertEqual(info["inlineTests"],[dict(file=LABELS,line=2)]*2)

    def test_nested_computation_and_aliased_operand(self):
        for method,more in [
            ('a=t+"i"\nreturn a if a=="ri" else "ri"',""),
            ('return second(t) if t=="r" else "r"','def second(a):\n    return a if a=="r" else "b"\n'),
            ('return t+"i" if t=="r" else "ri"',""),
        ]:
            r = view("paint(label(x))",method,more)
            self.assertEqual(result(r)["comparison"],"absent",result(r).get("reasons"))
            self.assertFalse(select(r,QUEUE)[0])
        self.assertEqual(result(view("paint(label(label(x)))"))["variableMasks"],[1])

    def test_helper_decision_precedes_the_predicate_using_it(self):
        for body in ('if label(x)=="r":\n    paint(x)', 'v=label(x)\nif v=="r":\n    paint(x)'):
            r = view(body)
            self.assertFalse(select(r,QUEUE)[0],result(r).get("reasons"))
            r = view(body.replace('"r"','"s"'))
            self.assertEqual(result(r)["comparison"],"present",result(r).get("reasons"))
            self.assertTrue(select(r,QUEUE)[0])

    def test_guard_only_actual_is_retained_in_the_caller_binding(self):
        r = view('a = "r"\nif x=="b":\n    a=label(x)\npaint(a)')
        self.assertEqual(result(r)["comparison"],"present",result(r).get("reasons"))
        self.assertEqual(result(r)["dataMasks"],[0])

    def test_unresolved_or_recursive_arm_remains_unknown(self):
        for name in ("label","unresolved"):
            r = view("paint(label(x))",f'return "r" if t=="r" else {name}(t)')
            self.assertEqual(result(r)["comparison"],"unknown")
            self.assertTrue(select(r,QUEUE)[0])

    def test_moved_condition_or_mismatched_argument_prevents_deferral(self):
        original = view("paint(label(x)+label(y))",CONSTANT)
        self.assertFalse(select(original,QUEUE)[0])
        for key in ("site","node","frame","count","test","binding"):
            with self.subTest(key=key):
                r = deepcopy(original)
                f = result(r)
                a,b = f["guards"]["routes"][0]["flow"]["helpers"]
                if key in ("node","frame"):
                    a[key] = b[key]
                elif key=="site":
                    a[key] = f["site"]
                elif key=="count":
                    a[key] = 0
                elif key=="test":
                    a[key] = "1"
                else:
                    f["guards"]["tests"][0]["node"] = f["guards"]["tests"][1]["node"]
                f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
                f["linkTag"] = tag(f)
                self.assertTrue(select(r,QUEUE)[0])
