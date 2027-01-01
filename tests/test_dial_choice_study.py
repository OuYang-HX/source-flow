from unittest import TestCase

from evaluation.quality import dial_choice_study as study


class DialChoice(TestCase):
    def test_choices_and_reached_pairs(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual([scan[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [1550,480,1070,1350])
        for model in ("setting","resource"):
            for split in ("calibration","heldout"):
                counts = result[model]["splits"][split]
                keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
                self.assertEqual([counts[k] for k in keys],[120,100,50,50,20,0,0,0])
