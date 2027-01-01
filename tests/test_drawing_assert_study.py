from unittest import TestCase
from evaluation.quality import drawing_assert_study as study


class DrawingAssertStudy(TestCase):
    def test_active_integer_assertions(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[108,100,8,68])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(40,10,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(20,20,0,0,0))
