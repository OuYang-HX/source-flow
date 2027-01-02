from unittest import TestCase
from evaluation.quality import local_scope_study as study


class LocalScopeStudy(TestCase):
    def test_lexical_scope(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[198,180,18,126])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(72,18,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(36,36,0,0,0))
