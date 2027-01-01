from unittest import TestCase
from evaluation.quality import ink_ratio_study as study


class InkRatioStudy(TestCase):
    def test_restricted_sql_ratios(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[71,20,51,63])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(8,2,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(4,4,0,0,0))
