"""Form-body decoding at a selected text position, with no URL resolution."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import word_form
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_text_acceptance import SRC, OPTIONS, QUEUE, ask, example, fact
from tests.test_word_rewrites import matches


def fields(extra="reject"):
    return dict(kind="form", mode="fields", fields=[dict(name="tint",minimum=1,maximum=1)], extra=extra)


def pairs(*items):
    return dict(kind="form", mode="pairs", pairs=[list(item) for item in items])


class FormTests(TestCase):
    def test_body_boundary_order_and_utf8(self):
        self.assertEqual(word_form.parse("?a=b=c&&=z&%26=%3D&g+g=%2b+&a=%FE&x=雪"),
                         (("?a","b=c"),("","z"),("&","="),("g g","+ "),("a","�"),("x","雪")))
        self.assertEqual(word_form.parse("a=%EF%BB%BF%25&a=%ZZ%"),(("a","\ufeff%"),("a","%ZZ%")))
        self.assertEqual(word_form.parse("&&&"),())
        self.assertEqual(word_form.parse("x&x&x"),(("x",""),)*3)

    def test_different_plus_handling_and_repeated_decoding(self):
        raw = SRC.replace("dusk", "red+blue").replace("Ochre", "red%2Bblue")
        actual = matches([dict(op="percent-decode",mode="form")],"red+blue")
        expected = matches([dict(op="percent-decode",mode="component")],"red+blue")
        f = fact(example(src=raw,actual=actual,expected=expected))
        self.assertEqual(f["actualRows"],[1])
        self.assertEqual(f["expectedRows"],[0,1])
        raw = raw.replace("%2B","%252B")
        twice = deepcopy(expected)
        twice["steps"] *= 2
        self.assertEqual(fact(example(src=raw,actual=twice,expected=expected))["disputed"],[1])

    def test_decode_before_counting_and_parse_once_per_distinct_text(self):
        raw = SRC.replace("dusk","tint=lime&ti%6et=mauve").replace("Ochre","tint=blue&dots")
        with patch.object(word_form,"parse",wraps=word_form.parse) as parse:
            report = example(src=raw,actual=fields("allow"),expected=fields())
            self.assertEqual(parse.call_count,2)
        f = fact(report)
        self.assertEqual(f["actualRows"],[1])
        self.assertEqual(f["expectedRows"],[])
        for blob in (json.dumps(f).encode(),context_json(report,queue=QUEUE)):
            self.assertNotIn(b"mauve",blob)
            self.assertNotIn(b"tint",blob)

    def test_ordered_sequence_and_queue_require_both_sides(self):
        raw = SRC.replace("dusk","b=1&b=2").replace("Ochre","b=2&b=1")
        target = pairs(("b","1"),("b","2"))
        report = example(src=raw,actual=target,expected=deepcopy(target))
        self.assertEqual(fact(report)["actualRows"],[0])
        self.assertFalse(select(report,QUEUE)[0])
        fact(report)["forms"].pop("expected")
        self.assertTrue(select(report,QUEUE)[0])

    def test_limit_is_not_a_negative(self):
        body = "x&"*129
        report = example(src=SRC.replace("dusk",body),actual=pairs(),expected=pairs())
        self.assertEqual(fact(report)["status"],"exhausted")
        self.assertTrue(select(report,QUEUE)[0])

    def test_reject_malformed_contracts(self):
        for bad in (dict(fields(),fields=fields()["fields"]*2),dict(fields(),extra="skip"),
                    dict(fields(),fields=[dict(name="",minimum=False,maximum=1)]),
                    dict(pairs(),pairs=[["solo"]]),dict(pairs(),pairs=[["x","\ud800"]]),
                    matches([dict(op="percent-decode",mode="guess")],"mint")):
            self.assertEqual(ask(dict(OPTIONS,actual=bad)).reason.value,"invalid_input")
