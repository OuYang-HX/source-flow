from unittest import TestCase

from evaluation.quality import mixed_review_study as study
from evaluation.quality.scaling import HERE, digest, read


class MixedStudy(TestCase):
    def test_same_evidence_across_platforms_and_individual_review(self):
        a,b = (read(study.ROOT/(os+".json")) for os in ("linux","windows"))
        for key in ("engine","inputs","script"):
            self.assertEqual(a[key],b[key])
        self.assertEqual(a["inputs"],digest(HERE/"mixed_review_cases.py"))
        self.assertEqual(a["script"],digest(HERE/"mixed_review_study.py"))
        self.assertEqual(a["results"].keys(),{"mixed","shared"})
        for name,report in a["results"].items():
            other = b["results"][name]
            self.assertEqual(report["items"],other["items"])
            self.assertEqual(report["byStatus"],other["byStatus"])
            self.assertEqual((report["rules"],report["files"]),(8,34))
            self.assertEqual(report["records"],160 if name=="shared" else 64)
            for target in (report,other):
                self.assertEqual(target["timesNs"].keys(),{"serial","batch"})
                for values in target["timesNs"].values():
                    self.assertEqual(len(values),3)
                    self.assertTrue(all(type(x) is int and x>0 for x in values))
