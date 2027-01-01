from unittest import TestCase
from evaluation.quality import fixed_handoff_study as study


class FixedHandoffStudy(TestCase):
    def test_ordered_value_and_reference_handoffs(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[44,40,4,28])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(16,4,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(8,8,0,0,0))
