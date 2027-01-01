from unittest import TestCase
from evaluation.quality import strip_interval_study as study


class BroadIntervals(TestCase):
    def test_old_vector_equivalence_and_new_interval_outcomes(self):
        counts = study.observations()
        self.assertEqual(counts["before"]["short"],counts["after"]["short"])
        for name in ("calibration","heldout"):
            a,b = counts["before"][name],counts["after"][name]
            self.assertEqual((a["U"],a["G"],a["kept"]),(80,20,100))
            self.assertEqual((b["E"],b["G"],b["kept"]),(80,20,60))
            self.assertEqual((b["FP"],b["FN"],b["W"],b["lostGuard"]),(0,0,0,0))
