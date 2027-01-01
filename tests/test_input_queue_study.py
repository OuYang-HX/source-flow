"""Reapply the output policy without rescanning any educational source."""
from collections import Counter
from unittest import TestCase

from evaluation.quality import input_queue_study as study


class InputQueueStudy(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = study.observations()

    def test_choice_splits_and_reported_trade_off(self):
        panel = self.results["choices"]
        self.assertEqual(len(panel["cells"]), 10)
        for split, count in panel["splits"].items():
            self.assertEqual([count[k] for k in ("inputs", "regular", "guards", "missing", "queue_fn",
                                                  "queue_guardFailures", "summary_fn", "kept_choice")],
                             [80, 60, 20, 0, 0, 0, 10, 10])
            self.assertEqual(count["queue_fp"], 10 if split == "heldout" else 0)
        self.assertEqual(panel["total"]["queue_selected"], 110)

    def test_original_labels_measure_retention_separately(self):
        groups = [self.results[name]["total"] for name in study.OLD]
        totals = sum(groups, Counter())
        self.assertEqual((totals["inputs"], totals["queue_selected"], totals["kept_choice"]), (440, 400, 85))
        self.assertEqual((totals["queue_guardFailures"], totals["queue_fp"]), (0, 86))
        for panel in self.results.values():
            self.assertTrue(all(panel["total"][k] == 0 for k in ("lost", "missing", "drift", "queue_fn")))
