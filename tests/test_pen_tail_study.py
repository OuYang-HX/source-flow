from unittest import TestCase

from evaluation.quality import pen_tail_study as study


class PenTail(TestCase):
    def test_caller_positions_and_exact_shortage_evidence(self):
        old = study.observations(study.ROOT/"initial")
        new = study.observations()
        self.assertEqual(old["scan"]["totals"]["keptAll"],210)
        self.assertEqual(new["scan"]["totals"]["keptAll"],200)
        self.assertEqual(new["nonnegative"]["total"]["inputs"],30)
        for model in study.MODELS:
            for side in (old,new):
                self.assertEqual(side[model]["total"]["wrong"]+side[model]["total"]["fn"],0)
                self.assertEqual(side[model]["total"]["guardFailures"],0)
            for split in ("calibration","heldout"):
                v = new[model]["splits"][split]
                self.assertEqual(v["exact"],v["regular"])
        self.assertEqual(len(new["quantity"]["cells"]),10)
        a = new["quantity"]["total"]
        self.assertEqual([a[k] for k in ("inputs","exact","guards","tp","tn","fp","fn")],
                         [290,210,80,90,120,0,0])
        self.assertEqual(len(study.tasks()),320)
