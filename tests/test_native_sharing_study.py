from unittest import TestCase
from evaluation.quality import native_sharing_study as study


class NativeSharingStudy(TestCase):
    def test_backing_storage_and_retained_positions(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[88,80,8,56])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(16,4,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(8,8,0,0,0))
