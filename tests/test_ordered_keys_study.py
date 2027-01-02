from unittest import TestCase
from evaluation.quality import ordered_keys_study as study


class OrderedKeysStudy(TestCase):
    def test_same_arrival_only(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[240,200,40,160])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(80,20,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(40,40,0,0,0))
