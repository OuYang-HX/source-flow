"""Two ordinary drawing callbacks with a potential interruption between events."""
from unittest import TestCase

from jstring.review import review
from jstring.review_context import _brief
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_callback_overlap import FIRST, SECOND, FACT, PATH, QUEUE, sketch, fact
from tests.test_review_contract import record


def page(first,second,query="update",point=FIRST):
    source = sketch(first,second)
    actions = dict(open="look",close="mark") if query=="active" else dict(read="look",write="mark")
    contract = dict(model="callback-interrupt",query=query,branches="zero-tests",register="listen",
                    enter="cover",leave="uncover",**actions)
    return review(None,{PATH:source.encode()},[record(PATH,source,point)],whole_match=True,
                  facts=FACT,contract=contract)


class CallbackInterrupt(TestCase):
    def test_reenabled_in_the_middle_even_when_both_ends_are_masked(self):
        report = page("cover(9)\nlook(2)\nuncover(9)\ncover(9)\nmark(2)", "mark(2)")
        self.assertEqual(fact(report)["windows"],[[2,4]]*4)
        self.assertEqual(fact(report)["witnesses"],[[1,0]]*4)
        self.assertTrue(select(report,QUEUE)[0])
        result = _brief(report["items"][0]["after"])["facts"][FACT]
        self.assertEqual(result["routes"][0]["afterLine"],4)
        self.assertEqual(result["routes"][0]["untilLine"],6)

    def test_later_read_replaces_earlier_read(self):
        report = page("look(2)\ncover(9)\nlook(2)\nmark(2)","mark(2)")
        self.assertEqual(fact(report)["comparison"],"absent")
        self.assertFalse(select(report,QUEUE)[0])
        damaged = fact(report)
        damaged["windows"][0] = [0,3]
        damaged["evidenceTag"] = digest({k:v for k,v in damaged.items() if k!="evidenceTag"})
        self.assertTrue(select(report,QUEUE)[0])

    def test_same_symbolic_key_used_as_mask_and_resource(self):
        body = "cover(v)\nlook(v)\nmark(v)"
        self.assertEqual(fact(page(body,"mark(9)"))["matching"],[])
        self.assertEqual(fact(page(body,"mark(v)"))["matching"],[0,3])

    def test_selected_direction_and_peer_masks(self):
        a,b = "look(2)\nmark(2)", "cover(7)\nmark(2)"
        self.assertEqual(fact(page(a,b))["matching"],[0,1,2,3])
        self.assertEqual(fact(page(a,b,point=SECOND))["matching"],[])

    def test_distinct_interleaved_intervals_and_dynamic_alias(self):
        first = "look(1)\nlook(2)\nmark(1)\nmark(2)"
        second = "look(v)\nmark(v)"
        report = page(first,second,"active")
        self.assertEqual(fact(report)["matching"],[1,3])
        self.assertEqual(fact(report)["windows"][1],[0,2])
        for body in ("look(1)","mark(1)",first.replace("(2)","(v)"),"smudge(v)"):
            report = page(first,body,"active")
            self.assertEqual(fact(report)["comparison"],"unknown")
            self.assertTrue(select(report,QUEUE)[0])
