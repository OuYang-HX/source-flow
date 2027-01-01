from unittest import TestCase
from evaluation.quality import ink_route_study as study


class Routes(TestCase):
    def test_replay_both_systems_and_each_split(self):
        results = study.observations()
        for split,positives in (("calibration",35),("heldout",42)):
            a,b = results["before"][split],results["after"][split]
            self.assertEqual((a["kept"],a["G"],a["U"],a["FP"]),(84,14,70,70-positives))
            self.assertEqual((b["kept"],b["G"],b["E"],b["TP"]),(14+positives,14,70,positives))
            self.assertEqual((b["W"],b["FP"],b["FN"],b["lostGuard"],b["!"]),(0,0,0,0,0))
