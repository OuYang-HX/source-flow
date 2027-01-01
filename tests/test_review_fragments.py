"""Partial context is an opt-in annotation. It can never replace primary facts."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import review_fragments as recovery
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_plan import review_rules
from jstring.review_queue import select
from tests.test_review_contract import record

FILE = "Paper.cpp"
RETURN = "return &mark;"
GOOD = "// 纸\r\nint *draw() { static int mark; "+RETURN+" }\r\n"
BAD = GOOD+"@ )\r\n"
FACT = "return_region"
CONTRACT = dict(model="automatic",minParameter=0,maxParameter=1)


def page(source=BAD,on=True):
    return review(None,{FILE:source.encode()},[record(FILE,source,RETURN)],whole_match=True,
                  facts=FACT,contract=CONTRACT,fragment_context=on)


class Fragments(TestCase):
    def test_negative_hint_never_closes_an_invalid_file(self):
        raw = page()
        self.assertEqual(raw["fragmentContext"],dict(attempted=1,shown=1,observations=1,budgetLimited=False))
        fragment = raw["items"][0]["after"]["fragment"]
        self.assertEqual(fragment["observation"]["comparison"],"absent")
        self.assertEqual(fragment["line"],2)
        self.assertEqual(raw["items"][0]["after"]["facts"][FACT]["status"],"invalid_source")
        self.assertTrue(select(raw,"return-region")[0])
        raw["items"][0]["after"]["fragment"]["text"] = "secret"
        brief = context_json(raw,queue="return-region")
        self.assertNotIn(b"secret",brief)
        self.assertNotIn(b"mark",brief)
        self.assertTrue(json.loads(brief)["items"][0]["after"]["fragment"]["contextOnly"])
        raw.pop("fragmentContext")
        raw["items"][0]["after"].pop("fragment")
        self.assertEqual(raw,page(on=False))

    def test_clean_input_does_not_touch_the_adapter(self):
        with patch.object(recovery,"Parser",side_effect=AssertionError):
            self.assertEqual(page(GOOD),page(GOOD,on=False))
        self.assertFalse(select(page(GOOD),"return-region")[0])
        with self.assertRaises(TypeError):
            page(on="yes")
        with self.assertRaises(ValueError):
            review(None,{FILE:BAD.encode()},fragment_context=True)

    def test_damage_in_owning_declaration_and_independent_sides(self):
        src = GOOD.replace("int mark;","int mark; @ )")
        broken = page(src)
        self.assertTrue(broken["sourceErrors"])
        self.assertNotIn("fragment",broken["items"][0]["after"])
        old,new = {FILE:BAD.encode()},{FILE:GOOD.encode()}
        report = review(old,new,[record(FILE,GOOD,RETURN)],before_records=[record(FILE,BAD,RETURN)],
                        whole_match=True,facts=FACT,contract=CONTRACT,fragment_context=True)
        item, = report["items"]
        self.assertIn("fragment",item["before"])
        self.assertNotIn("fragment",item["after"])
        self.assertTrue(select(report,"return-region")[0])

    def test_limits_only_affect_hint(self):
        for field in ("_BYTES","_TOTAL","_WINDOWS","_SITES","_FILES","_NODES"):
            with patch.object(recovery,field,0):
                report = page()
                self.assertTrue(report["fragmentContext"]["budgetLimited"])
                self.assertTrue(select(report,"return-region")[0])
                self.assertNotIn("fragment",report["items"][0]["after"])

    def test_multi_rule_contexts_use_one_budget_and_one_region(self):
        plan = {"shape":dict(match=True,fact="syntax"),
                "lifetime":dict(match=True,fact=FACT,contract=CONTRACT,queue="return-region"),
                "again":dict(match=True,fact=FACT,contract=CONTRACT,queue="return-region")}
        rows = [record(FILE,BAD,RETURN,name) for name in plan]
        with patch.object(recovery,"Inspector",wraps=recovery.Inspector) as fresh, \
             patch.object(recovery,"_signal",wraps=recovery._signal) as observe:
            batch = review_rules(None,{FILE:BAD.encode()},rows,plan=plan,fragment_context=True)
            self.assertEqual((fresh.call_count,observe.call_count),(1,2))
        reports = [g["report"] for g in batch["groups"]]
        self.assertEqual(sum(r["fragmentContext"]["shown"] for r in reports),3)
        with patch.object(recovery,"_SITES",1):
            limited = review_rules(None,{FILE:BAD.encode()},rows,plan=plan,fragment_context=True)
            self.assertEqual(sum(g["report"]["fragmentContext"]["shown"] for g in limited["groups"]),1)

    def test_invalid_encoding_and_non_match_keep_existing_behavior(self):
        raw = GOOD.encode()+b"\xff"
        plain = review(None,{FILE:raw},[record(FILE,GOOD,RETURN)],whole_match=True,facts="syntax")
        self.assertTrue(plain["sourceErrors"])
        self.assertEqual(plain,review(None,{FILE:raw},[record(FILE,GOOD,RETURN)],whole_match=True,
                                      facts="syntax",fragment_context=True))
        shifted = record(FILE,BAD,"turn &mark")
        result = review(None,{FILE:BAD.encode()},[shifted],whole_match=True,facts="syntax",fragment_context=True)
        self.assertNotIn("fragment",result["items"][0]["after"])
