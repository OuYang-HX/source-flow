from unittest import TestCase

from evaluation.quality import shape_delta as delta
from evaluation.quality.scaling import HERE

ROOT = HERE/"results"/"shape_documents"


class DocumentRegression(TestCase):
    def test_public_regression(self):
        prior = ROOT.parent/"shape_patterns"/"public.json"
        a,linux = delta.observations(ROOT,prior)
        b,windows = delta.observations(ROOT/"windows",prior)
        self.assertEqual(a["new"],"58dfb4bfd61bfe22fb411db765c4e448c1b6e2bcedbc7752ab1a25fbaae27a50")
        self.assertEqual(b["new"],"898289d0414e0b6c5cda2febcc0db65983da3381219cca0480d1e5a009af11c0")
        for key in ("families","engine","scores"):
            self.assertEqual(linux[key],windows[key])
        self.assertEqual(a["changes"],b["changes"])
        for ext in ("js","py"):
            self.assertEqual(a["changes"][ext],dict(changed=86,gained=86,lost=0,newWrong=0,
                newMiss=0,newFalsePositive=0,lostUnknown=0))
