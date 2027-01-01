from unittest import TestCase

from evaluation.quality import pigment_callback_study as study


class PigmentCallback(TestCase):
    def test_paths_and_selection_on_both_splits(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual([scan[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [1470,240,1230,1370])
        for split in ("calibration","heldout"):
            counts = result["operation"]["splits"][split]
            self.assertEqual([counts[k] for k in ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")],
                             [120,100,50,50,20,0,0,0])
