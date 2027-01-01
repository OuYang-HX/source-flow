"""Locked results for singletons from multiple callers."""
from unittest import TestCase

from evaluation.quality import constant_pair_study as study


class ConstantPairStudy(TestCase):
    def test_all_revisions_and_queue_invariants(self):
        results = study.observations()
        self.assertEqual(results["scan"]["totals"],dict(candidates=189, inputs=168, reached=168, unlabelled=21))
        total = results["total"]
        self.assertEqual((total["selected"],total["oldSelected"]), (56,84))
        self.assertEqual((total["oldBytes"],total["bytes"]), (151247,107967))
        self.assertEqual(len(results["cells"]),7)
        for lane in results["cells"].values():
            self.assertEqual(set(lane),{"calibration","holdout"})
            for c in lane.values():
                self.assertEqual((c["selected"],c["guards"],c["exact"],c["tp"],c["tn"]),(4,2,4,2,2))
                for k in ("wrong","unknown","guardFailures","missing","lost","fp","fn"):
                    self.assertEqual(c[k],0,k)
