from unittest import TestCase
from evaluation.quality import tone_condition_study as study


class ToneConditionStudy(TestCase):
    def test_true_false_and_unresolved(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[440,440,0,264])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(88,22,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(44,44,0,0,0))
