from unittest import TestCase
from evaluation.quality import paint_status_study as study


class PaintStatusStudy(TestCase):
    def test_returned_status_comparisons(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[200,200,0,120])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(80,20,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(40,40,0,0,0))
