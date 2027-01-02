from unittest import TestCase
from evaluation.quality import reused_mix_study as study


class ReusedMixStudy(TestCase):
    def test_available_integer_terms(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[821,200,621,741])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(80,20,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(40,40,0,0,0))
