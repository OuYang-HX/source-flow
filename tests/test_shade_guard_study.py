from unittest import TestCase
from evaluation.quality import shade_guard_study as study


class ShadeGuardStudy(TestCase):
    def test_lower_and_upper_limits_of_reaching_inputs(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[260,220,40,172])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(88,22,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(44,44,0,0,0))
