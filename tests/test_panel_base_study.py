from unittest import TestCase

from evaluation.quality import panel_base_study as study


class ClassContracts(TestCase):
    def test_keep_unmarked_classes_in_the_denominator(self):
        result = study.observations()
        counts = result["scan"]["totals"]
        self.assertEqual([counts[k] for k in ("candidates","reached","keptOutside","keptAll")],[88,32,56,76])
        for name in study.MODELS:
            for split in ("calibration","heldout"):
                sub = result[name]["splits"][split]
                self.assertEqual([sub[k] for k in ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")],
                                 [8,6,3,3,2,0,0,0])
