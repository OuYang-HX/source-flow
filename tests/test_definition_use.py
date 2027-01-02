"""Question-specific PR queues check direct uses of one exact definition."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.definition_use import _tag
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FACT,QUEUE = "definition_use","definition-use"
FILE = "layout.py"
MIXED = "if width == 0:\n    pad = 2\nreturn pad"


def source(body):
    return "def style(width):\n    pad = 7\n    "+body.replace("\n","\n    ")+"\n"


def report(body,prop="unused",*,whole=False,before=None):
    src = source(body)
    base = source(before) if before else None
    opts = dict(property=prop)
    text = "pad"
    if whole:
        text = "pad = 7"
        opts["selection"] = "write"
    def row(s):
        return record(FILE,s,text,start=s.index(text))
    return review({FILE:base.encode()} if base else None,{FILE:src.encode()},[row(src)],
                  before_records=[row(base)] if base else None,facts=FACT,contract=opts,whole_match=True)


def result(page):
    return page["items"][0]["after"]["facts"][FACT]


class DefinitionUse(TestCase):
    def test_a_copy_counts_as_a_direct_read(self):
        for code in ("pad = pad + 1\nreturn 0","copy = pad\nreturn 0","paint(pad)","return pad"):
            page = report(code,whole=True)
            self.assertEqual(result(page)["usage"],"must",result(page)["reasons"])
            self.assertFalse(select(page,QUEUE)[0])

    def test_only_one_arm_reads_before_overwrite(self):
        for question,expected in (("unused",False),("may-drop",True)):
            page = report(MIXED,question)
            f = result(page)
            self.assertEqual(f["usage"],"may",f["reasons"])
            self.assertEqual([p["line"] for p in f["firstUses"]],[5])
            self.assertEqual([(p["kind"],p["line"]) for p in f["stops"]],[("overwrite",4)])
            self.assertEqual(bool(select(page,QUEUE)[0]),expected)

    def test_never_read_or_no_exit(self):
        for code,reason in (("pad = 3\nreturn pad","overwrite"),("return 1","exit"),
                            ("while True:\n    pass","cycle")):
            page = report(code)
            f = result(page)
            self.assertEqual(f["usage"],"never",f["reasons"])
            self.assertIn(reason,[s["kind"] for s in f["stops"]])
            self.assertTrue(f["lossPath"])
            self.assertTrue(select(page,QUEUE)[0])
            info = json.loads(context_json(page,queue=QUEUE))["items"][0]["after"]["facts"][FACT]
            self.assertEqual(info["usage"],"never")

    def test_opaque_code_and_conditional_reads_are_not_proofs(self):
        for code in ("change()\nreturn pad","return width and pad","return blend(pad if width else 0)"):
            page = report(code)
            self.assertEqual(result(page)["usage"],"unknown")
            self.assertTrue(select(page,QUEUE)[0])

    def test_replay_does_not_lose_a_missing_arm(self):
        original = report(MIXED,before="return pad")
        self.assertFalse(select(original,QUEUE)[0])
        for key in ("truncated","edge","wrong","use","status"):
            r = deepcopy(original)
            f = result(r)
            if key=="truncated":
                f["events"].pop()
            elif key=="edge":
                f["events"][0]["next"] = [False]
            elif key=="wrong":
                f["definition"]["line"] = 100
            elif key=="use":
                f["firstUses"] = []
            else:
                f["usage"] = "must"
            f["useTag"] = _tag(f)
            self.assertTrue(select(r,QUEUE)[0],key)
        removed = report("return 1",before="return pad")
        self.assertTrue(select(removed,QUEUE)[0])

    def test_read_position_and_parameter_are_not_writes(self):
        src = source("return pad")
        inspector = Inspector({FILE:src})
        for token in ("pad","width"):
            i = src.rindex(token)
            req = Request(FILE,i,i+len(token),FACT,{"property":"unused"})
            self.assertEqual(inspector.decide(req).answer["facts"][FACT]["comparison"],"unknown")
