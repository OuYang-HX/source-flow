from unittest import TestCase

from evaluation.quality import hierarchy_study as study


class AllocationReplay(TestCase):
    def test_unchanged_positions_and_prior_cohort(self):
        obs = study.observations()
        self.assertEqual(obs["public"], dict(inputs=74, unknown=16, gained=6, lost=0, conflicts=0,
                                             wrong=0, standaloneWrong=0))
        self.assertEqual(obs["matrices"]["combined"], {
            "alias/alias": 22, "alias/unknown": 4, "distinct/distinct": 36, "distinct/unknown": 12})
        self.assertEqual(obs["matrices"]["allocated"], {
            "alias/alias": 12, "alias/unknown": 14, "distinct/distinct": 28, "distinct/unknown": 20})
        for split in ("calibration", "heldout"):
            self.assertEqual(obs["lessons"]["default"][split], {"unknown": 8, "guard": 4})
            self.assertEqual(obs["lessons"]["allocated"][split], {"exact": 8, "guard": 4})
