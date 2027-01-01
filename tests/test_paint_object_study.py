from unittest import TestCase

from evaluation.quality import paint_object_study as study


class ColoredObjects(TestCase):
    def test_raw_reports_input_rows_and_nonselected_calls(self):
        data = study.observations()
        top = data["scan"]["totals"]
        self.assertEqual([top[k] for k in ("inputs","reached","unlabelled","keptAll")],[48,48,15,43])
        for model in study.MODELS:
            for split in ("calibration","heldout"):
                row = data[model]["splits"][split]
                self.assertEqual([row[k] for k in ("inputs","exact","tp","tn","fn","fp","guards","guardFailures")],
                                 [12,10,5,5,0,0,2,0])
