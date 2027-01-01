"""Event evidence remains local to a question, including in cached decisions."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FACT, QUEUE = "argument_policy","argument-policy"
ABI = dict(model="integer-event",abi="c8-s16-i32",index=0)
FILE = "palette.cpp"


class EventProof(TestCase):
    def test_retagged_contradiction_is_not_a_negative(self):
        call = "show(36451U + 13U)"
        src = "void draw(){ " + call + "; }"
        report = review(None,{FILE:src.encode()},[record(FILE,src,call)],whole_match=True,
                        facts=FACT,contract=dict(ABI,event="wrap-add"))
        self.assertFalse(select(report,QUEUE)[0])
        self.assertNotIn(b"36451",context_json(report,queue=QUEUE))
        for change in ({"band":"above"},{"sources":[0,2]},{"sources":[True,1]},{"type":"i32"}):
            damaged = deepcopy(report)
            f = damaged["items"][0]["after"]["facts"][FACT]
            f["steps"][-1].update(change)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(damaged,QUEUE)[0])

    def test_distinct_questions_and_mutation(self):
        call = "show((unsigned char)(-1))"
        src = "void draw(){ " + call + "; }"
        view = Inspector({FILE:src})
        start = src.index(call)
        rows = view.decide_many([Request(FILE,start,start+len(call),FACT,dict(ABI,event=e))
                                 for e in ("narrowing","wrap-sub","negative-to-unsigned")])
        facts = [row.answer["facts"][FACT] for row in rows]
        self.assertEqual([f["comparison"] for f in facts],["present","absent","present"])
        self.assertEqual(facts[0]["occurrences"],facts[2]["occurrences"])
        facts[0]["steps"].clear()
        self.assertTrue(facts[1]["steps"])
        self.assertTrue(facts[2]["steps"])

    def test_terminal_only_vs_unknown_and_actual_parameter_conversion(self):
        def read(call, event, helper=""):
            src = helper + "void draw(){ " + call + "; }"
            view = Inspector({FILE:src})
            start = src.index(call)
            return view.decide(Request(FILE,start,start+len(call),FACT,
                                       dict(ABI,event=event))).answer["facts"][FACT]
        self.assertTrue(read("show((short)40000U)","narrowing")["terminalOnly"])
        self.assertEqual(read("show((short)40000U)","wrap-add")["comparison"],"unknown")
        helper = "unsigned int stripe(unsigned short part){ return part; } "
        self.assertEqual(read("show(stripe(65536U))","narrowing",helper)["comparison"],"present")
        for call in ("show(2147483647 + 1)", "show(1 << 31)", "show(-5 >> 1)",
                     "show((int)4294967295U - 3)", "show(8U >> 4294967295U)"):
            self.assertEqual(read(call,"wrap-sub")["comparison"],"unknown",call)

    def test_layer_bound_and_reserved_names(self):
        for expr in ("1U" + " + 1U"*40, "recur(2U)","show(3U)"):
            site = f"show({expr})"
            src = "unsigned recur(unsigned x){return recur(x);} void draw(){ " + site + "; }"
            report = review(None,{FILE:src.encode()},[record(FILE,src,site)],whole_match=True,
                            facts=FACT,contract=dict(ABI,event="wrap-add"))
            self.assertTrue(select(report,QUEUE)[0])
            self.assertFalse(report["items"][0]["after"]["facts"][FACT]["complete"])
