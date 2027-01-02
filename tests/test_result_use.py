"""The first explicit test must see the same result on every incoming path."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.result_use import _tag
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FACT,QUEUE = "result_use","result-use"
OPT = dict(property="unchecked")
FILE = "sheet.py"


def picture(tail,call="shade(n)"):
    return f"def paint(n):\n    code = {call}\n    "+tail.replace("\n","\n    ")+"\n"


def report(tail,call="shade(n)",previous=None):
    src = picture(tail,call)
    base = picture(tail,previous) if previous else None
    policy = dict(OPT,receiver="qualified") if "." in call else OPT
    return review({FILE:base.encode()} if base else None,{FILE:src.encode()},[record(FILE,src,call)],
                  before_records=[record(FILE,base,previous)] if base else None,
                  whole_match=True,facts=FACT,contract=policy)


def result(r):
    return r["items"][0]["after"]["facts"][FACT]


CHECK = "if copy < 0:\n    return"
BOTH = "copy = code\nif n < 0:\n    code = 1\nelse:\n    code = 3\n"+CHECK


class ResultUse(TestCase):
    def test_mutually_exclusive_aliases_are_never_unioned(self):
        one = report("copy = code\nif n < 0:\n    copy = 1\n"+CHECK)
        f = result(one)
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual(len(f["checks"]),1)
        self.assertTrue(f["uncheckedPath"])
        self.assertTrue(select(one,QUEUE)[0])
        self.assertIn("uncheckedPathLines",json.loads(context_json(one,queue=QUEUE))["items"][0]["after"]["facts"][FACT])

    def test_copies_in_both_arms_and_first_check_cut(self):
        for tail in (BOTH,"if n < 0:\n    copy = code\nelse:\n    copy = code\n"+CHECK,
                     "copy = code\nif -1 == (copy):\n    return\nsend(code)"):
            page = report(tail)
            self.assertEqual(result(page)["comparison"],"absent",result(page).get("reasons"))
            self.assertFalse(select(page,QUEUE)[0])

    def test_early_exit_and_last_copy(self):
        for body,reason in (("if n > 1:\n    return\nif code != 0:\n    return","return"),
                            ("copy = code\ncode = 2\ncopy = 0","overwrite")):
            f = result(report(body))
            self.assertEqual(f["comparison"],"present",f.get("reasons"))
            self.assertEqual(f["uncheckedExits"][0]["kind"],reason)

    def test_uncertain_transfers_and_invalid_policies(self):
        for body in ("return code","blend(code)","val = code + 1","while n > 0:\n    copy = code"):
            page = report(body)
            self.assertEqual(result(page)["comparison"],"unknown")
            self.assertTrue(select(page,QUEUE)[0])
        src = picture(BOTH)
        p = src.index("shade(n)")
        for options in ({},dict(property="used"),dict(OPT,receiver="exact"),dict(OPT,helper="direct")):
            item = Request(FILE,p,p+8,FACT,options)
            self.assertEqual(Inspector({FILE:src}).decide(item).reason.value,"invalid_input")

    def test_qualified_or_renamed_target(self):
        same = report(BOTH,"canvas.shade(n)","canvas.shade(n)")
        self.assertFalse(select(same,QUEUE)[0])
        for old,new in (("canvas.shade(n)","panel.shade(n)"),("shade(n)","color(n)")):
            page = report(BOTH,new,old)
            self.assertTrue(select(page,QUEUE)[0])

    def test_replay_before_deferring(self):
        page = report(BOTH)
        self.assertFalse(select(page,QUEUE)[0])
        for change in ("checks","edges","slot","path","disconnected","repeated"):
            tampered = deepcopy(page)
            f = result(tampered)
            if change=="checks":
                f["checks"] = []
            elif change=="edges":
                next(e for e in f["events"] if e["kind"]=="compare" and "next" in e)["next"].pop()
            elif change=="slot":
                f["events"][0]["slot"] = False
            elif change=="path":
                f["uncheckedPath"] = [0]
            elif change=="disconnected":
                f["events"].append(f["events"][0])
            else:
                f["events"][0]["next"] = [1]
                f["events"][1]["next"] = [1]
            f["resultTag"] = _tag(f)
            self.assertTrue(select(tampered,QUEUE)[0],change)

    def test_implicit_return_in_rust_is_not_a_discard(self):
        path,src = "sheet.rs","fn tone(n: i32) -> i32 { shade(n) }"
        start = src.index("shade(")
        d = Inspector({path:src}).decide(Request(path,start,start+8,FACT,OPT))
        self.assertEqual(d.answer["facts"][FACT]["comparison"],"unknown")
