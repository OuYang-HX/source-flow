"""Opt-in source escapes remain distinct from subsequent text operations."""
from copy import deepcopy
from unittest import TestCase

from evaluation.quality import normal_form_study as adapter
from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record
from tests.test_text_acceptance import FACT, NAME, OPTIONS, QUEUE, SRC, ask, fact
from tests.test_word_rewrites import matches


def exact(word):
    return dict(kind="allow",case="exact",words=[word])


def page(src, **opts):
    return review(None,{NAME:src.encode()},[record(NAME,src,"ink")],captures="X",facts=FACT,contract=opts)


class LiteralAcceptance(TestCase):
    def test_quote_and_tab_in_every_procedural_adapter(self):
        for lang,ext in adapter.LANGS.items():
            if lang=="sql":
                continue
            with self.subTest(lang=lang):
                name = "Panel."+ext
                # Preserve the source split between a complete escape and plain text.
                src,a,b = adapter._entry(lang,"abcd")
                src = src.replace('"ab"',r'"a\t"').replace('"cd"',r'"c\""')
                if lang == "rust":
                    src = src.replace('"abcd"',r'"a\tc\""')
                pos = src.encode().rindex(b"draw(")+5
                req = Request(name,pos,pos+(b-a),FACT,dict(actual=exact('a\tc"'),expected=exact("other"),
                                                          relation="different",literals="common"))
                result = Inspector({name:src}).decide(req)
                self.assertEqual(adapter._result(result),"Y",lang)

    def test_one_source_escape_and_one_percent_operation(self):
        src = SRC.replace("dusk",r"\u0025"+"62lue").replace("Ochre","blue")
        opts = dict(actual=matches([dict(op="percent-decode",mode="component")],"blue"),
                    expected=exact("blue"),relation="different",literals="common")
        p = page(src,**opts)
        self.assertEqual(fact(p)["disputed"],[0])
        self.assertIn(b'"literals":"common"',context_json(p,queue=QUEUE).replace(b" ",b""))
        self.assertNotIn(b"62lue",context_json(p,queue=QUEUE))
        opts["actual"] = exact("blue")
        same = page(src,**opts)
        self.assertFalse(select(same,QUEUE)[0])
        damaged = deepcopy(same)
        fact(damaged).pop("literals")
        self.assertTrue(select(damaged,QUEUE)[0])

    def test_default_and_common_do_not_share_literal_interpretation(self):
        src = SRC.replace("dusk",r"\u0064usk")
        start = src.encode().rindex(b"ink")
        base = dict(actual=exact("dusk"),expected=exact("dusk"),relation="different")
        requests = [Request(NAME,start,start+3,FACT,opts)
                    for opts in (base,dict(base,literals="common"),base)]
        batch = Inspector({NAME:src}).decide_many(requests)
        isolated = [Inspector({NAME:src}).decide(req) for req in requests]
        self.assertEqual([r.to_dict() for r in batch],[r.to_dict() for r in isolated])
        self.assertEqual(batch[1].answer["facts"][FACT]["actualRows"],[0])
        self.assertFalse(batch[0].answer["facts"][FACT]["complete"])

    def test_unknown_escapes_and_invalid_options(self):
        for value in (r"\uD800", r"\x60", r"\U00000041"):
            p = page(SRC.replace("dusk",value),**dict(OPTIONS,literals="common"))
            self.assertTrue(select(p,QUEUE)[0])
            self.assertFalse(fact(p)["complete"])
        for extra in (dict(literals=True),dict(literals="auto"),dict(literals="common",nulls="possible")):
            self.assertEqual(ask(dict(OPTIONS,**extra)).reason.value,"invalid_input")
