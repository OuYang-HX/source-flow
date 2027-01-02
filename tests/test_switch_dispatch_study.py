from unittest import TestCase
from evaluation.quality import switch_dispatch_study as study


class SwitchDispatchStudy(TestCase):
    def test_dispatch_and_crossings(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[300,300,0,180])
        for model,langs in (("gap",8),("cross",7)):
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(8*langs,2*langs,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),
                                 (4*langs,4*langs,0,0,0))
