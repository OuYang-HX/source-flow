from unittest import TestCase

from evaluation.quality import pencil_exit_study as study


class PencilExits(TestCase):
    def test_identity_and_completion_on_both_splits(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual([scan[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [1070,240,830,970])
        for split in ("calibration","heldout"):
            counts = result["cursor"]["splits"][split]
            self.assertEqual([counts[k] for k in ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")],
                             [120,100,50,50,20,0,0,0])
