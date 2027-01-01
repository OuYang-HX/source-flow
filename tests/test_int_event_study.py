from unittest import TestCase

from evaluation.quality import int_event_study as study


class IntegerEventStudy(TestCase):
    def test_all_events_selected_and_other_calls_kept(self):
        results = study.observations()
        total = results["scan"]["totals"]
        self.assertEqual([total[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [166,120,46,118])
        for mode in study.MODELS:
            for lang in ("c","cpp"):
                for split in ("calibration","heldout"):
                    counts = results[mode]["cells"][lang][split]
                    keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
                    self.assertEqual([counts[k] for k in keys],[5,4,2,2,1,0,0,0])
