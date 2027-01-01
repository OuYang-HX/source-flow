from unittest import TestCase
from evaluation.quality import brush_unwind_study as study


class BrushUnwindStudy(TestCase):
    def test_obligations_and_abrupt_completions(self):
        result = study.observations()
        total = result["scan"]["totals"]
        self.assertEqual([total[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [1463,312,1151,1333])
        for split in ("calibration","heldout"):
            counts = result["brush"]["splits"][split]
            keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
            self.assertEqual([counts[k] for k in keys],[156,130,65,65,26,0,0,0])
