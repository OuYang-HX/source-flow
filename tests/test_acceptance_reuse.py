"""Sharing a small recognizer table must not share answers or bypass validation."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, counted_words
from tests.test_text_acceptance import FACT, NAME, SRC

P = dict(kind="counted",pattern="^(Ochre|dusk){1,2}$")
Q = dict(kind="counted",pattern="dusk")


def job(text, actual=P, expected=Q, relation="different"):
    start = text.rindex("ink)")
    return Request(NAME,start,start+3,FACT,dict(actual=deepcopy(actual),
                   expected=deepcopy(expected),relation=relation))


class RecognizerReuse(TestCase):
    def test_cross_site_and_across_directions(self):
        text = SRC+"\n"+SRC.replace("paint","sketch").replace("dusk","mist")
        requests = [job(SRC),job(text),job(text,Q,P),job(SRC,relation="missing")]
        view = Inspector({NAME:text})
        baseline = [view.decide(q).to_dict() for q in requests]
        with patch.object(counted_words, "compile_counted", wraps=counted_words.compile_counted) as build:
            result = view.decide_many(requests)
            self.assertEqual([d.to_dict() for d in result],baseline)
            self.assertEqual(build.call_count,2)
            result[0].answer["facts"][FACT]["actualRows"].clear()
            self.assertEqual(baseline[1],result[1].to_dict())
            self.assertEqual([d.to_dict() for d in view.decide_many(requests)],baseline)
            self.assertEqual(build.call_count,4)

    def test_invalid_shapes_and_grammars_do_not_hit(self):
        q = job(SRC)
        batch = [q,job(SRC,dict(P,unknown=3)),job(SRC,dict(P,kind="pattern")),
                 job(SRC,dict(P,pattern=[P["pattern"]])),job(SRC,relation=None),q]
        replies = Inspector({NAME:SRC}).decide_many(batch)
        self.assertEqual([d.reason.value for d in replies],["solved"]+["invalid_input"]*4+["solved"])
        self.assertEqual(replies[0].to_dict(), replies[-1].to_dict())

    def test_larger_than_cache(self):
        requests = [job(SRC,dict(P,pattern=f"(Ochre|dusk|red{i})")) for i in range(15)]
        view = Inspector({NAME:SRC})
        control = [view.decide(q).to_dict() for q in requests]
        replies = view.decide_many(requests+requests[::-1])
        self.assertEqual([r.to_dict() for r in replies],control+control[::-1])
