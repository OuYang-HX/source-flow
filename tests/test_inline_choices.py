"""Conditional expression arms use the same input as the observation."""
from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_choice_words import BASE, PANEL, QUEUE, caption, page, result


def emit(value,selection="argument"):
    call = "canvas.emit("+value+")"
    src = "from labels import label\ndef paint(title):\n    "+call+"\n"
    return page({PANEL:src,"art/labels.py":'def label(x):\n    return x+"!"\n'},
                PANEL,value if selection=="argument" else call,dict(BASE,selection=selection))


class InlineChoices(TestCase):
    def test_direct_observation_and_an_argument_to_a_linked_helper(self):
        value = 'title if title=="ink" else "ink"'
        for expr in (value,"label("+value+")"):
            for selection in ("argument","sequence"):
                for fallback,want in (('"ink"',False),('"other"',True)):
                    actual = expr.replace('else "ink"',"else "+fallback)
                    r = emit(actual,selection)
                    f = result(r)
                    self.assertEqual(f["comparison"],"present" if want else "absent",f.get("reasons"))
                    self.assertEqual(bool(select(r,QUEUE)[0]),want)

    def test_nested_and_concatenated_choices(self):
        for value in ('(x if x=="ink" else "ink") if y=="blue" else "ink"',
                      '("ab" if x=="r" else "a")+("c" if x=="r" else "bc")'):
            r = caption("paint("+value+")")
            self.assertEqual(result(r)["comparison"],"absent",result(r).get("reasons"))
            self.assertFalse(select(r,QUEUE)[0])

    def test_later_decision_uses_the_chosen_arm(self):
        src = 'a=x if x=="ink" else "gold"\nif a=="gold":\n    paint(a)'
        r = caption(src)
        self.assertFalse(select(r,QUEUE)[0],result(r).get("reasons"))
        src = 'a=x if x=="ink" else "gold"\nb="n" if a=="ink" else "m"\npaint(b)'
        self.assertEqual(result(caption(src))["comparison"],"present")

    def test_unrelated_conditional_vector_is_not_evaluated(self):
        r = caption('p = "left" if y=="z" else "right"\npaint(x if x=="r" else "r")')
        f = result(r)
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual(f["guardTests"],1)
        self.assertEqual([o["index"] for o in f["origins"]],[0])

    def test_unselected_arms_still_require_an_understood_expression(self):
        r = emit('title if title=="ink" else missing(title)')
        self.assertEqual(result(r)["comparison"],"unknown")
        self.assertTrue(select(r,QUEUE)[0])

    def test_arms_must_belong_to_the_condition_in_their_own_frame(self):
        original = emit('title if title=="ink" else "ink"')
        self.assertFalse(select(original,QUEUE)[0])
        for corrupt in ("remove","move","node","decision"):
            r = deepcopy(original)
            f = result(r)
            flow = f["guards"]["routes"][0]["flow"]
            arm, = flow["expressions"]
            if corrupt=="remove":
                del flow["expressions"]
            elif corrupt=="move":
                arm["site"] = f["site"]
            elif corrupt=="node":
                arm["node"] = 1
            else:
                arm["test"] = "0"
            f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
            f["linkTag"] = tag(f)
            self.assertTrue(select(r,QUEUE)[0])
