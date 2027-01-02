from unittest import TestCase
from evaluation.quality import content_comparison_study as study


class ContentComparisonStudy(TestCase):
    def test_contents(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[120,120,0,72])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(48,12,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(24,24,0,0,0))
