"""Replay the frozen comparison without running source selection."""
from unittest import TestCase

from evaluation.quality import origin_agreement_study as study


class OriginStudy(TestCase):
    def test_frozen_answers_and_partitions(self):
        result = study.observations()
        self.assertEqual(result["scan"]["totals"],
                         dict(inputs=160, reached=160, candidates=300, unlabelled=140))
        t = result["total"]
        self.assertEqual((t["oldSelected"], t["selected"], t["regular"], t["guards"]),
                         (150, 100, 120, 40))
        self.assertEqual((t["old_fp"], t["fp"], t["lost"], t["guardFailures"]), (50, 0, 0, 0))
        self.assertEqual(len(result["cells"]), 10)
        for groups in result["cells"].values():
            self.assertEqual(set(groups), {"calibration", "heldout"})
            for row in groups.values():
                self.assertEqual((row["tp"], row["tn"], row["guards"], row["selected"]), (3, 3, 2, 5))
        self.assertEqual((t["oldSent"], t["sent"]), (181878, 120669))
