from unittest import TestCase

from evaluation.quality import native_key_study as study


class NativeWriteStudy(TestCase):
    def test_choices_and_reached_pairs(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual([scan[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [1320,144,1176,1260])
        for model in ("slot","batch"):
            for split in ("calibration","heldout"):
                counts = result[model]["splits"][split]
                keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
                self.assertEqual([counts[k] for k in keys],[36,30,15,15,6,0,0,0])
