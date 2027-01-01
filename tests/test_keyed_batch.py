"""Require byte-for-byte equivalent public answers on mixed keyed batches."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector,Request,keyed_calls
from tests.test_keyed_routes import OPTIONS,ROUTES,PATH,FACT


SRC = """def show(k):
    if k != 0:
        verify(k)
        mark(k)
    else:
        mark(2)
    revoke(2)
    mark(5)
def paint(x):
    show(x)
def shade(x):
    verify(2)
    show(0)
def alone(k):
    revoke(5)
    mark(9)
    verify(k)
    mark(4)
"""


def request(site,options=ROUTES):
    i = SRC.index(site)
    return Request(PATH,i,i+len(site),FACT,options)


class KeyedBatch(TestCase):
    def compare(self,items):
        view = Inspector({PATH:SRC})
        expected = [view.decide(item).to_dict() for item in items]
        answers = view.decide_many(items)
        self.assertEqual([a.to_dict() for a in answers],expected)
        return answers

    def test_both_arms_thresholds_unrelated_procedures_and_unselected_calls(self):
        self.compare([request(site,opts) for opts in (
            ROUTES,dict(ROUTES,allowed=1),dict(ROUTES,entry="shade"),
            dict(ROUTES,entry="alone"),dict(ROUTES,transitions={"verify":[1,1]}),
            dict(ROUTES,entry="show"),OPTIONS,
            dict(ROUTES,entry="paint",transitions={"verify":[1,2,0],"revoke":[0,1,2]},allowed=4))
            for site in ("verify(k)","mark(2)","mark(k)","mark(9)","mark(5)")])

    def test_local_constants_are_interned_per_observation(self):
        items = [request(k,OPTIONS) for k in ("mark(9)","mark(4)","mark(9)")]
        answers = self.compare(items)
        a,_,b = [r.answer["facts"][FACT] for r in answers]
        a["paths"][0]["events"][0]["sites"][0]["line"] = 777
        self.assertNotEqual(a,b)

    def test_one_neutral_graph_per_batch_and_detached_public_proofs(self):
        view = Inspector({PATH:SRC})
        items = [request("mark(k)"),request("mark(5)"),request("mark(2)",dict(ROUTES,allowed=1))]
        with patch.object(keyed_calls,"compile_slice",wraps=keyed_calls.compile_slice) as build:
            first = view.decide_many(items)
            self.assertEqual(build.call_count,1)
            view.decide_many(items)
            self.assertEqual(build.call_count,2)
        a,b,c = [r.answer["facts"][FACT] for r in first]
        self.assertEqual([x["visits"] for x in (a,b,c)],[[0,1],[1,1],[1,0]])
        a["program"][0]["body"][0]["args"].clear()
        self.assertEqual(b["program"][0]["body"][0]["args"],[-1])
