"""Correlated branches, identity, refusal and report evidence for drawing handles."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_handle_protocol import MARKERS
from tests.test_handle_typestate import FACT, FILE, HELPERS, QUEUE, TABLE, request, solve
from tests.test_review_contract import record


OPTIONS = dict(TABLE, branches="zero-tests")
GOOD = MARKERS + HELPERS + """def sketch(flag, spare):
    x = newpen(4927)
    y = newpen(4927)
    if flag == 0:
        dip(x)
    else:
        dip(y)
    if flag != 0:
        x = y
    draw(x)
"""
MIXED = GOOD.replace("flag !=", "spare !=")


def page(text):
    return review(None, {FILE:text.encode()}, [record(FILE, text, "draw(x)")],
                  whole_match=True, facts=FACT, contract=OPTIONS)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class ConditionalIdentities(TestCase):
    def test_immutable_condition_and_separate_identities(self):
        self.assertEqual(solve(GOOD)["reason"], "unsupported")
        result = page(GOOD)
        f = fact(result)
        self.assertEqual(f["comparison"], "absent", f.get("reasons"))
        self.assertEqual(f["inputs"], 4)
        self.assertEqual([p["rows"] for p in f["paths"]], [[0, 1], [2, 3]])
        self.assertEqual([p["selectedHandle"] for p in f["paths"]], [0, 1])
        self.assertEqual(f["disallowed"], [])
        self.assertFalse(select(result, QUEUE)[0])
        self.assertNotIn("4927", json.dumps(result))

    def test_different_parameter_splits_and_keeps(self):
        result = page(MIXED)
        f = fact(result)
        self.assertEqual(f["comparison"], "present")
        self.assertEqual(f["disallowed"], [1, 2])
        self.assertEqual([p["selectedState"] for p in f["paths"]], [1, 0, 0, 1])
        raw = context_json(result, queue=QUEUE)
        self.assertEqual(json.loads(raw)["queue"]["selected"], 1)
        self.assertIn(b'"witnessRow":1', raw.replace(b" ", b""))
        self.assertNotIn(b"flag", raw)

    def test_shared_summary_and_repeated_query_isolation(self):
        src = GOOD.replace("dip(x)", "x = ready(y,x)").replace("dip(y)", "y = ready(x,y)")
        obj = Inspector({FILE:src})
        q = request(src, branches="zero-tests")
        a, b = obj.decide_many([q, q])
        self.assertEqual(a.to_dict(), b.to_dict())
        self.assertEqual(a.reason.value, "solved")
        p, r = a.answer["facts"][FACT]["paths"]
        self.assertEqual([p["summaries"], r["summaries"]], [1, 1])
        p["events"].clear()
        self.assertEqual(obj.decide(q).to_dict(), b.to_dict())

    def test_nested_guard_prunes_impossible_arm(self):
        src = GOOD.replace("        dip(x)", """        if flag != 0:
            stray(x)
        else:
            dip(x)""")
        self.assertFalse(select(page(src), QUEUE)[0])
        self.assertEqual(solve(src.replace("if flag != 0:", "if spare != 0:", 1),
                               branches="zero-tests")["reason"], "unsupported")

    def test_limits_and_unmodelled_arms_do_not_leak_partial_evidence(self):
        for inner, status in (("flag = x", "unsupported"), ("new_slot = x", "unsupported"),
                              ("stray(y)", "unsupported")):
            f = fact(page(GOOD.replace("dip(x)", inner)))
            self.assertEqual(f["status"], status)
            self.assertNotIn("paths", f)
        many = GOOD.replace("flag, spare", "flag, spare, a, b, c")
        self.assertEqual(solve(many, branches="zero-tests")["reason"], "exhausted")
        for policy in ("eager", 1, True, None):
            self.assertEqual(solve(GOOD, branches=policy)["reason"], "invalid_input")

    def test_invalid_partition_or_history_cannot_defer(self):
        original = page(GOOD)
        for edit in (lambda f: f["paths"].pop(),
                     lambda f: f["paths"][0]["rows"].pop(),
                     lambda f: f["paths"][1]["tests"][0].update(taken=True),
                     lambda f: f["paths"][1]["tests"][0].update(equal=False),
                     lambda f: f["paths"][1].update(selectedState=True),
                     lambda f: f["paths"][0]["history"].clear(),
                     lambda f: f["paths"][1].update(rows=[True, 3]),
                     lambda f: f["parameters"].reverse(),
                     lambda f: f.update(disallowed=[3])):
            copy = deepcopy(original)
            edit(fact(copy))
            self.assertTrue(select(copy, QUEUE)[0])
