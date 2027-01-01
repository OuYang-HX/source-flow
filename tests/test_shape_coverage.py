"""Recompute prior/public deltas plus adversarial boundaries of anonymous schema paths."""
from copy import deepcopy
import json
from unittest import TestCase

from evaluation.quality import shape_delta as delta
from evaluation.quality.scaling import HERE
from jstring.review_queue import select
from tests.test_value_schema import answer, page, QUEUE, FACT


class SharedLocations(TestCase):
    def test_public_deltas_on_both_hosts(self):
        root = HERE/"results"/"shape_coverage"
        prior = root.parent/"shape_equality"/"public.json"
        a,linux = delta.observations(root,prior)
        b,windows = delta.observations(root/"windows",prior)
        self.assertEqual(a["new"],"d8bb0f0971e63943614698081d4e4a7aaf45a7e1a87036392de3645cfbde0d71")
        self.assertEqual(b["new"],"41dd989280c7b45cfa6b22d3809d586ff866be4f484da8590a09193865f03a4d")
        for key in ("families","engine","scores"):
            self.assertEqual(linux[key],windows[key])
        self.assertEqual(a["changes"],b["changes"])
        for ext in ("js","py"):
            self.assertEqual(a["changes"][ext],dict(changed=189,gained=189,lost=0,newWrong=0,
                newMiss=0,newFalsePositive=0,lostUnknown=0))

    def test_composition_and_anonymous_paths(self):
        schema = {"$defs":{"inkStyles":{"allOf":[{"properties":{"secretInk":{"const":"purple"}}}]}},
                  "$ref":"#/$defs/inkStyles/allOf/0","unevaluatedProperties":False}
        report = page("draw({secretInk:'purple'})",schema)
        self.assertFalse(select(report,QUEUE)[0])
        for name in ["inkStyles","secretInk","purple"]:
            self.assertNotIn(name,json.dumps(report))
        bad = deepcopy(report)
        f = bad["items"][0]["after"]["facts"][FACT]
        f["schema"]["$ref"] = "#/$defs/d0/allOf/2"
        self.assertTrue(select(bad,QUEUE)[0])
        self.assertFalse(answer("draw({secretInk:'purple',rim:2})",schema)["valid"])

    def test_only_schema_locations_and_exact_pointer_indices(self):
        schema = {"$defs":{"pad":{"properties":{"layer":{"prefixItems":[{"minLength":2}]}}}}}
        root = "#/$defs/pad/properties/layer/prefixItems/"
        self.assertFalse(answer('draw("a")',{**schema,"$ref":root+"0"})["valid"])
        for tail in ("00","0/minLength","0~2","1","-","-1"):
            self.assertEqual(answer('draw("a")',{**schema,"$ref":root+tail})["comparison"],"unknown")

    def test_share_targets_without_expanding_and_bound_execution(self):
        defs = {"leaf":{"type":"string"}}
        ref = {"$ref":"#/$defs/leaf"}
        for i in range(10):
            defs[str(i)] = {"allOf":[dict(ref) for _ in range(4)]}
            ref = {"$ref":"#/$defs/"+str(i)}
        # Even when path length is small, the number of applications can be exponential.
        self.assertEqual(answer('draw("blue")',{"$defs":defs,**ref})["status"],"exhausted")
        small = {"$defs":dict(list(defs.items())[:6]),"$ref":"#/$defs/4"}
        result = answer('draw("blue")',small)
        self.assertTrue(result["valid"])
        self.assertLess(len(json.dumps(result["schema"])),2000)
