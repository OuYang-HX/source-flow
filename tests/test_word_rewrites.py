"""Finite acceptance after transformations, including privacy and work limits."""
from copy import deepcopy
import json
from unicodedata import unidata_version
from unittest import TestCase
from unittest.mock import patch

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record
from tests.test_text_acceptance import FACT, NAME, OPTIONS, QUEUE, SRC, ask, fact


def replace(old, new, scope="all"):
    return dict(op="replace", old=old, new=new, scope=scope)


def normalized(form):
    return dict(op="normalize", form=form)


def matches(steps, word):
    return dict(kind="rewrite",steps=steps,test=dict(kind="allow",case="exact",words=[word]))


def example(src, **overrides):
    return review(None,{NAME:src.encode()},[record(NAME,src,"ink")],captures="X",facts=FACT,
                  contract=dict(OPTIONS,**overrides))


def trial(value, steps, word):
    src = SRC.replace("dusk",value).replace("Ochre",value)
    return example(src=src,actual=matches(steps,word),
                   expected=dict(kind="pattern",pattern=".*"),relation="different")


class WordRewrites(TestCase):
    def test_nonoverlap_edges_and_order(self):
        for mode, expected in (("prefix","tbbb"),("suffix","bbbt"),("first","tbbb"),
                               ("last","bbbt"),("all","ttb")):
            answer=trial("bbbbb",[replace("bb","t",mode)],expected)
            self.assertEqual(fact(answer)["actualRows"],[0,1],mode)
            self.assertFalse(select(answer,QUEUE)[0])
        for scope in ("prefix","suffix"):
            self.assertEqual(fact(trial("abe",[replace("b","",scope)],"abe"))["actualRows"],[0,1])
        one,two = replace("☆","◆"),replace("◆","")
        self.assertFalse(select(trial("☆iris",[one,two],"iris"),QUEUE)[0])
        self.assertEqual(fact(trial("☆iris",[two,one],"iris"))["disputed"],[0,1])
        self.assertFalse(fact(trial("①",[replace("①","①①")],"①①"))["disputed"])

    def test_normalize_and_order_across_source_fragments(self):
        src=SRC.replace('"dusk"', '"e" + "\u0301"').replace("Ochre","é")
        for form,word in (("NFC","é"),("NFKC","é"),("NFD","e\u0301"),("NFKD","e\u0301")):
            p=example(src=src,actual=matches([normalized(form)],word),
                      expected=dict(kind="counted",pattern=".{1,2}"))
            f=fact(p)
            self.assertEqual(f["actualRows"],[0,1])
            self.assertEqual(f["rewrites"]["unicode"],unidata_version)
            self.assertFalse(select(p,QUEUE)[0])
            q=deepcopy(p)
            fact(q)["rewrites"].pop("unicode")
            self.assertTrue(select(q,QUEUE)[0])
        first=normalized("NFKC")
        second=replace("A","ink")
        self.assertFalse(fact(trial("Ａ",[first,second],"ink"))["disputed"])
        self.assertEqual(fact(trial("Ａ",[second,first],"ink"))["disputed"],[0,1])

    def test_nested_mutation_and_privacy(self):
        opts=dict(OPTIONS,actual=matches([replace("Ochre","VIOLET")],"VIOLET"))
        def records():
            opts["actual"]["steps"][0].clear()
            opts["actual"]["test"]["words"].clear()
            yield record(NAME,SRC,"ink",start=SRC.rindex("ink"))
        p=review(None,{NAME:SRC.encode()},records(),captures="X",facts=FACT,contract=opts)
        self.assertEqual(fact(p)["actualRows"],[1])
        for page in (json.dumps(p),context_json(p,queue=QUEUE).decode()):
            self.assertNotIn("VIOLET",page)
            self.assertNotIn("Ochre",page)

    def test_invalid_input(self):
        r=matches([normalized("NFC")],"ink")
        for step in ([], {}, {"op":"normalize","form":"NFF"},dict(normalized("NFC"),limit=3),
                     replace("","a"),replace("a","b","once"),replace("a","x"*17),
                     replace("\ud800","a"),replace(1,""),replace("a",[])):
            self.assertEqual(ask(dict(OPTIONS,actual=dict(r,steps=[step]))).reason.value,"invalid_input")
        for recipe in (dict(r,steps=[]),dict(r,steps=r["steps"]*5),dict(r,test=r),dict(r,test=None),
                       dict(r,test={"kind":"pattern","pattern":"("})):
            self.assertEqual(ask(dict(OPTIONS,actual=recipe)).reason.value,"invalid_input")

    def test_budget_failure_retains_no_partial_answer(self):
        for p in (trial("e"*270,[replace("e","x"*16)],"ink"),
                  trial("e"*400,[normalized("NFKC")]*4,"ink")):
            self.assertTrue(select(p,QUEUE)[0])
            self.assertEqual(fact(p)["status"],"exhausted")
            self.assertEqual(fact(p)["actualRows"],[])
        with patch("jstring.text_acceptance._WORK", 20):
            self.assertEqual(fact(trial("a",[replace("a","y"*16)],"z"))["status"],"exhausted")
