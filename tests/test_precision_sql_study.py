from unittest import TestCase

from evaluation.quality import precision_sql_study as study


class PrecisionSQLStudy(TestCase):
    def test_selected_columns_and_unlabelled_inner_queries(self):
        result = study.observations()
        total = result["scan"]["totals"]
        self.assertEqual([total[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [168,56,112,148])
        for split in ("calibration","heldout"):
            for mode in study.MODELS:
                counts = result[mode]["splits"][split]
                expected = (11,9,5,4,2) if mode.startswith("exact") else (3,2,1,1,1)
                keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
                self.assertEqual([counts[k] for k in keys],[*expected,0,0,0])
