from unittest import TestCase

from evaluation.quality import key_write_study as study


class KeyWriteStudy(TestCase):
    def test_choices_and_reached_pairs(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual([scan[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [1862,336,1526,1722])
        for model in ("slot","batch"):
            for split in ("calibration","heldout"):
                counts = result[model]["splits"][split]
                keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
                self.assertEqual([counts[k] for k in keys],[84,70,35,35,14,0,0,0])
