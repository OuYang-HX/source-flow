"""Source pattern contracts are directional and keep the observation private."""
import json
from unittest import TestCase

from jstring.review_context import _brief
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_text_acceptance import FACT, QUEUE, ask, example, fact


def page(a,b,expected,direction="excess"):
    src = f'def paint(day):\n    ink = "{b}" if day else "{a}"\n    draw(ink)\n'
    return example(src=src,actual=dict(kind="source-pattern"),
                   expected=dict(kind="counted",pattern=expected),relation=direction)


class PatternRows(TestCase):
    def test_incomparable_and_one_sided_rows(self):
        for query,indices in (("excess",[0]),("missing",[0,1]),("different",[0,1])):
            report = page("red|blue","blue","blue|ochre",query)
            f = fact(report)
            self.assertEqual(f["disputed"],indices)
            self.assertEqual(f["excessRows"],[0])
            self.assertEqual(f["missingRows"],[0,1])
            by_row = {i:g for g in f["languages"] for i in g["rows"]}
            self.assertEqual(by_row[0],dict(rows=[0],excessLength=3,missingLength=5))
            self.assertTrue(select(report,QUEUE)[0])
            self.assertNotIn("ochre",json.dumps(f))
            summary = _brief(report["items"][0]["after"])["facts"][FACT]
            self.assertEqual((summary["patternCount"],summary["missingCount"]),(2,2))

    def test_empty_word_and_empty_difference_are_distinct(self):
        result = page("red*","(red)*","red+","different")
        self.assertTrue(any(g["excessLength"]==0 for g in fact(result)["languages"]))
        result = page("(red)+","red","red(red)*")
        self.assertEqual(fact(result)["comparison"],"absent")
        self.assertFalse(select(result,QUEUE)[0])
        self.assertEqual(fact(result)["missingRows"],[1])

    def test_overlapping_rows_cannot_support_defer(self):
        report = page("blue","green","blue|green")
        self.assertFalse(select(report,QUEUE)[0])
        f = fact(report)
        f["languages"][1]["rows"] = f["languages"][0]["rows"]
        f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
        self.assertTrue(select(report,QUEUE)[0])

    def test_invalid_actual_kept_and_invalid_policy_rejected(self):
        for candidate in ("(?=ink)ink","a{99}","[b-a]"):
            report = page(candidate,"ink","ink")
            self.assertEqual(fact(report)["comparison"],"unknown")
            self.assertTrue(select(report,QUEUE)[0])
        for spec in (dict(kind="pattern",pattern="[*"),dict(kind="allow",case="exact",words=["ink"])):
            self.assertEqual(ask(dict(actual=dict(kind="source-pattern"),expected=spec,
                                     relation="excess")).reason.value,"invalid_input")

    def test_state_exhaustion_is_not_containment(self):
        from unittest.mock import patch
        with patch("jstring.pattern_product.STATES",1):
            packet = page("ink","blue","ink|blue")
        self.assertEqual(fact(packet)["status"],"exhausted")
        self.assertTrue(select(packet,QUEUE)[0])
