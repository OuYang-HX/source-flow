from unittest import TestCase
from evaluation.quality import palette_logic_study as study


class PaletteLogicStudy(TestCase):
    def test_truth_and_where_effects_with_registered_cards(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[770,220,550,682])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(88,22,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(44,44,0,0,0))
