from unittest import TestCase

from evaluation.quality import pen_sql_study as study


class SqlSuffix(TestCase):
    def test_same_tasks_separate_transport(self):
        scores = study.observations()
        self.assertEqual(scores["scan"]["totals"]["reached"],32)
        self.assertEqual(scores["scan"]["totals"]["keptAll"],20)
        self.assertEqual(scores["nonnegative"]["total"]["exact"],3)
        count = scores["quantity"]["total"]
        self.assertEqual([count[k] for k in ("inputs","tp","tn","fp","fn","guards","guardFailures","wrong")],
                         [29,9,12,0,0,8,0,0])
