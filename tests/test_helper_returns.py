"""Check all returned values, including the last fallback after a chain."""
from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_return_choices import QUEUE, result, view


CALL = "paint(label(x))"
FIRST = 'if t=="ink":\n    return t\n'


class HelperReturns(TestCase):
    def test_elif_separate_exits_and_nested_returns(self):
        for extra in ('elif t=="red":\n    return "ink"\nreturn "ink"',
                      'elif t=="red":\n    return "ink"\nelse:\n    return "ink"',
                      'if t=="red":\n    return "ink"\nreturn "ink"',
                      'else:\n    if t=="red":\n        return "ink"\n    return "ink"'):
            for ending,want in (("ink","absent"),("blue","present")):
                with self.subTest(extra=extra,ending=ending):
                    r = view(CALL,FIRST+extra[:-4]+ending+'"')
                    self.assertEqual(result(r)["comparison"],want,result(r).get("reasons"))
                    self.assertEqual(bool(select(r,QUEUE)[0]),want=="present")

    def test_local_before_the_first_guard(self):
        r = view(CALL,'p=t+"k"\nif p=="ak":\n    return p\nreturn "ak"')
        self.assertEqual(result(r)["comparison"],"absent")
        self.assertFalse(select(r,QUEUE)[0])

    def test_infeasible_second_return(self):
        r = view(CALL,FIRST+'if t=="ink":\n    return "blue"\nreturn "ink"')
        self.assertFalse(select(r,QUEUE)[0],result(r).get("reasons"))

    def test_later_caller_check_can_select_a_return(self):
        method = FIRST+'return "other"'
        one = view('if label(x)=="ink":\n    paint(x)',method)
        other = view('if label(x)=="other":\n    paint(x)',method)
        self.assertFalse(select(one,QUEUE)[0],result(one).get("reasons"))
        self.assertEqual(result(other)["comparison"],"present")
        self.assertTrue(select(other,QUEUE)[0])

    def test_incomplete_or_effectful_exit_cannot_be_postponed(self):
        for method in (FIRST,FIRST+'label(x)\nreturn "ink"',FIRST+'return opaque(t)',
                       'if t=="ink":\n    draw(t)\n    return t\nreturn "ink"',
                       'if t=="ink":\n    return\nreturn "ink"'):
            with self.subTest(method=method):
                report = view(CALL,method)
                self.assertEqual(result(report)["comparison"],"unknown")
                self.assertTrue(select(report,QUEUE)[0])

    def test_early_fallback_cannot_be_moved_inside_the_if_on_replay(self):
        good = view(CALL,FIRST+'return "ink"')
        self.assertFalse(select(good,QUEUE)[0])
        bad = deepcopy(good)
        f = result(bad)
        e, = f["guards"]["routes"][0]["flow"]["helpers"]
        self.assertEqual(e["form"],"early")
        e["form"] = "if"
        f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
        f["linkTag"] = tag(f)
        self.assertTrue(select(bad,QUEUE)[0])
