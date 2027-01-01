"""Terminal roles are defined by the question, even on repeated branch queries."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, handle_syntax
from jstring.review_queue import select
from tests.test_handle_markers import analyze, fact, QUESTION
from tests.test_handle_protocol import FILE, OPTIONS, source


class InventoryRoles(TestCase):
    def test_other_family_release_is_an_observation(self):
        src = source("x = blue(2713); draw(x); store(x); rub(x)",
                     "def blue(v): return v\ndef store(v): pass\n")
        opts = dict(OPTIONS, model="wrong-family", classify="markers",
                    otherAcquire="blue", otherRelease="store")
        report = analyze(src, ["blue(2713)", "draw(x)", "store(x)", "rub(x)"], options=opts)
        self.assertEqual([fact(r)["comparison"] for r in report["items"]],
                         ["support", "support", "absent", "unknown"])
        self.assertEqual([fact(r)["marker"]["role"] for r in report["items"][:2]],
                         ["otherAcquire", "use"])
        items, counts = select(report, QUESTION)
        self.assertEqual([fact(r)["comparison"] for r in items], ["unknown"])
        self.assertEqual((counts["answered"],counts["supporting"]), (1,2))
        self.assertNotIn("2713",json.dumps(report))
        self.assertEqual(len(select(report, "handle-state")[0]),3)

    def test_a_release_cannot_appear_as_support_for_a_release_query(self):
        src = source("x = newpen(4); draw(x); rub(x)")
        opts = dict(OPTIONS, model="double-release", classify="markers")
        simple = analyze(src, ["draw(x)"], options=opts)
        for role in ("release","otherRelease","clear","transition","otherAcquire"):
            report = deepcopy(simple)
            fact(report["items"][0])["marker"]["role"] = role
            self.assertTrue(select(report, QUESTION)[0],role)

    def test_cost_support_has_no_amounts_or_ledger(self):
        src = source("x = newpen(2713); rub(x); draw(x)")
        opts = dict(OPTIONS, model="peak-cost", maximum=6241, classify="markers")
        report = analyze(src, ["newpen(2713)", "rub(x)", "draw(x)"], options=opts)
        self.assertEqual(select(report, QUESTION)[1]["supporting"],2)
        self.assertEqual(select(report, QUESTION)[1]["answered"],1)
        self.assertNotIn("2713",json.dumps(report))
        self.assertNotIn("6241",json.dumps(report))
        for row in report["items"][:2]:
            self.assertNotIn("amountsHidden",fact(row))

    def test_share_successful_syntax_only_within_batch(self):
        src = source("x = newpen(4); draw(x); rub(x)")
        def req(item, **args):
            start = src.rindex(item)
            return Request(FILE,start,start+len(item),"handle_state",dict(OPTIONS,classify="markers",**args))
        for extra in ({}, dict(branches="zero-tests")):
            requests = [req("newpen(4)",**extra),req("draw(x)",**extra),
                        req("rub(x)",**extra),req("draw(x)",model="double-release",**extra)]
            with patch.object(handle_syntax,"module", wraps=handle_syntax.module) as modules, \
                 patch.object(handle_syntax,"marker", wraps=handle_syntax.marker) as checked:
                inspector = Inspector({FILE:src})
                batch = inspector.decide_many(requests)
                self.assertEqual((modules.call_count,checked.call_count),(1,3))
                expected = [inspector.decide(q).to_dict() for q in requests]
                self.assertEqual([d.to_dict() for d in batch],expected)
                self.assertGreater(modules.call_count,1)

    def test_a_value_returning_marker_is_not_a_void_marker(self):
        src = source("x = newpen(4); draw(x)")
        pos = src.index("newpen(4)")
        def q(**kwargs):
            return Request(FILE,pos,pos+9,"handle_state",dict(OPTIONS,classify="markers",**kwargs))
        a,b = Inspector({FILE:src}).decide_many([q(),q(acquire="rub",release="newpen")])
        self.assertEqual(a.reason.value,"solved")
        self.assertEqual(b.reason.value,"unsupported")
