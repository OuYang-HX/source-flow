"""Operation reachability is conditioned on invocation, independent of the channel."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FILE, FACT, QUEUE = "card.py", "call_contexts", "call-contexts"
OPTIONS = dict(model="callback-operation",register="attach",operation="blend",branches="zero-tests")
SITE = "attach(6193, swatch)"
SOURCE = """def stroke(x):
    blend(x)
def swatch(n):
    if n == 0:
        return
    stroke(n)
def setup():
    attach(6193, swatch)
"""
SKIP = SOURCE.replace("    stroke(n)", "    if n == 0:\n        stroke(n)")


def inspect(src):
    page = review(None,{FILE:src.encode()},[record(FILE,src,SITE)],whole_match=True,
                  facts=FACT,contract=OPTIONS)
    return page,page["items"][0]["after"]["facts"][FACT]


class CallbackOperations(TestCase):
    def test_not_channel_and_direct_witness(self):
        for text,expected in ((SOURCE,[1]),(SOURCE.replace("n == 0","n != 0"),[0])):
            page,f = inspect(text)
            self.assertEqual(f["comparison"],"present",f.get("reasons"))
            self.assertEqual(f["matching"],expected)
            self.assertEqual(f["scope"]["line"],3)
            self.assertEqual(f["owner"]["line"],7)
            self.assertEqual([s["line"] for s in f["paths"][expected[0]]["events"][0]["sites"]],[6,2])
            self.assertTrue(select(page,QUEUE)[0])
            summary = context_json(page,queue=QUEUE)
            for atom in (b"6193",b"swatch",b"blend",b"stroke"):
                self.assertNotIn(atom,summary)

    def test_negative_and_inconsistent_proof(self):
        page,f = inspect(SKIP)
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertFalse(select(page,QUEUE)[0])
        for edit in (lambda g:g.update(scope=g["owner"]),lambda g:g.update(reached=[False,True]),
                     lambda g:g["paths"][0].update(events=[{"sites":[]}]),
                     lambda g:g["paths"][0].update(rows=[1]),lambda g:g["paths"][0].update(exit={})):
            altered,proof = deepcopy((page,f))
            edit(proof)
            proof["evidenceTag"] = digest({k:v for k,v in proof.items() if k!="evidenceTag"})
            self.assertTrue(select(altered,QUEUE)[0])

    def test_declared_footprint(self):
        for before,after in (("blend(x)","stroke(x)"),("blend(x)","swirl(x)"),("blend(x)","blend(foo(x))"),
                             ("stroke(x):","stroke(blend):"),("    attach","    stroke(3)\n    attach"),
                             ("swatch(n):","swatch(n,q):"),("blend(x)","attach(3, swatch)")):
            report,f = inspect(SOURCE.replace(before,after))
            self.assertEqual(f["comparison"],"unknown",before)
            self.assertNotIn("paths",f)
            self.assertTrue(select(report,QUEUE)[0])
        start = SOURCE.index(SITE)
        for op in ("attach",None,"swatch.run"):
            q = Request(FILE,start,start+len(SITE),FACT,dict(OPTIONS,operation=op))
            self.assertEqual(Inspector({FILE:SOURCE}).decide(q).reason.value,"invalid_input")
