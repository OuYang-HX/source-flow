"""Pattern budgets, source privacy and public paired reports."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase

from evaluation.quality import pattern_reference as ref, shape_delta as delta
from evaluation.quality.scaling import HERE, digest, read
from jstring.review_queue import select
from tests.test_value_schema import answer, page, QUEUE, FACT

ROOT = HERE/"results"/"shape_patterns"


class NamePatterns(TestCase):
    def test_no_private_members_or_patterns_in_report(self):
        schema = {"patternProperties":{"^palette":{"pattern":"[a-z]+brush"}}}
        report = page("draw({paletteCover:'flatbrush'})",schema)
        self.assertFalse(select(report,QUEUE)[0])
        for word in ("palette","Cover","brush","[a-z]"):
            self.assertNotIn(word,json.dumps(report))
        for masks in ([True,2],[1],[],[0,4]):
            bad = deepcopy(report)
            bad["items"][0]["after"]["facts"][FACT]["domain"]["matches"] = masks
            self.assertTrue(select(bad,QUEUE)[0])

    def test_data_dependent_work_and_operator_limits(self):
        many = {"patternProperties":{str(i):True for i in range(33)}}
        self.assertEqual(answer("draw({})",many)["status"],"exhausted")
        unrolled = {"pattern":"[a-z]{64}"}
        result = answer("draw('"+"b"*1000+"')",unrolled)
        self.assertEqual(result["status"],"exhausted")
        self.assertNotIn("domain",result)
        self.assertTrue(answer("draw('a b_1')",{"pattern":r"^\w\s\w_\d$"})["valid"])
        self.assertFalse(answer("draw('１')",{"pattern":r"^\d$"})["valid"])

    def test_anonymous_replay_and_repeated_name(self):
        contract = {"propertyNames":{"pattern":"^rim"},
                    "patternProperties":{"^rim":{"pattern":"^rim"}},
                    "unevaluatedProperties":False}
        src = "draw({rim:'rim',rimB:'rim'})"
        self.assertEqual(answer(src,contract)["domain"]["matches"],[1,1])
        self.assertFalse(select(page(src,contract),QUEUE)[0])
        self.assertTrue(select(page(src.replace("'rim'","'ink'"),contract),QUEUE)[0])

    def test_reference_definition(self):
        data = read(ROOT/"reference.json")
        self.assertEqual(data["inputs"],sha256(ref._json(list(ref.cases()))).hexdigest())
        self.assertEqual(data["script"],digest(Path(ref.__file__)))
        self.assertEqual(data["expected"],"cf3bc0c1dce38f1b666dad9b4d0fdb7341468eb0fca565f2e67cddb48f879df9")
        self.assertEqual((data["pairs"],data["differences"]),(210741,0))

    def test_public_regression(self):
        prior = ROOT.parent/"shape_coverage"/"public.json"
        a,linux = delta.observations(ROOT,prior)
        b,windows = delta.observations(ROOT/"windows",prior)
        self.assertEqual(a["new"],"c824e57ac355412ce9d3ce14ab4ffd4a2f6c31e95f402828b1bdb63e3524a703")
        self.assertEqual(b["new"],"554a4ba889fb72c2b333eede1c8c9f6018b5b44fbe2f28c791553e71f548ba7d")
        for key in ("families","engine","scores"):
            self.assertEqual(linux[key],windows[key])
        self.assertEqual(a["changes"],b["changes"])
        for ext in ("js","py"):
            self.assertEqual(a["changes"][ext],dict(changed=80,gained=80,lost=0,newWrong=0,
                newMiss=0,newFalsePositive=0,lostUnknown=0))
