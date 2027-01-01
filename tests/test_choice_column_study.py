from unittest import TestCase

from evaluation.quality import choice_column_study as study


class ChoiceColumnsReplay(TestCase):
    def test_choices_and_reached_pairs(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual([scan[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [157,48,109,137])
        for model in ("setting","resource"):
            for split in ("calibration","heldout"):
                counts = result[model]["splits"][split]
                keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
                self.assertEqual([counts[k] for k in keys],[12,10,5,5,2,0,0,0])
