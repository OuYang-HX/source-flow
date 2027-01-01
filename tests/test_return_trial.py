from unittest import TestCase

from evaluation.quality import return_trial as trial


class ReturnTrial(TestCase):
    def test_frozen_finite_observations(self):
        results = trial.observations()
        self.assertEqual(results["school"], {"exact": 120, "guards": 20})
        self.assertEqual(results["attempted"], 4)
        scores = results["external"]
        self.assertEqual((scores["calibration"]["selected"], scores["heldout"]["selected"]), (12, 6))
        t = scores["total"]
        self.assertEqual((t["inputs"], t["tp"], t["fp"], t["tn"], t["fn"]), (22, 9, 9, 4, 0))
        self.assertEqual((t["unknownPositive"], t["unknownNegative"], t["positiveOnNegative"]), (6, 8, 1))
