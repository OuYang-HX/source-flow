from collections import Counter
from unittest import TestCase

from evaluation.quality import case_ribbons_study as study
from evaluation.quality.scaling import digest


class CaseRibbonObservations(TestCase):
    def test_null_only_positions_and_all_guards(self):
        scores = study.observations()
        self.assertEqual(digest(study.ROOT/"layer.json"), "aa38cb9694e89417faeb3b3e4078d9a5d51584d721d6c0d8516d82818c1ecf5e")
        scan = scores["scan"]["totals"]
        self.assertEqual((scan["candidates"],scan["reached"],scan["unlabelled"]), (120,120,0))
        for m in study.MODELS:
            for split in ("calibration", "heldout"):
                r = Counter(scores[m]["cells"]["sql"][split])
                self.assertEqual((r["regular"],r["tp"],r["tn"],r["exact"],r["guards"],r["selected"]),
                                 (4,2,2,4,2,4))
                self.assertEqual((r["plain_fp"], r["binary_fn"]), (2,2 if split=="heldout" else 0))
                self.assertFalse(sum(r[k] for k in ("wrong","unknown","guardFailures","missing","fp","fn")))
