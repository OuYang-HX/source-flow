"""Exact earlier outputs, per-language labels and conservative guards."""
from unittest import TestCase

from evaluation.quality import origin_trial as core
from evaluation.quality.accumulators_study import TRIAL


class AccumulatorStudy(TestCase):
    def test_backwards_origins(self):
        obs = TRIAL.observations()
        meta = core.read(TRIAL.root/"checks.json")
        packet = core.branch_probe.load(TRIAL.root/"replies.json.gz",meta["raw"])
        earlier = dict(hits=packet["hits"],answers={k:a["old"] for k,a in packet["answers"].items()})
        self.assertEqual(core.atlas._hash(earlier),
                         "678b83930f917bdc57130f1b6f3bf3023e518542e938f46e9dd98aebf884883e")
        self.assertEqual(obs["scan"]["totals"],dict(candidates=435,unlabelled=315,inputs=120,reached=120))
        self.assertEqual((obs["total"]["old_sent"],obs["total"]["new_sent"]),(122902,84536))
        self.assertEqual(len(obs["cells"]),6)
        for groups in obs["cells"].values():
            self.assertEqual(set(groups),{"calibration","holdout"})
            for row in groups.values():
                self.assertEqual((row["old_unknown"],row["new_exact"],row["guards"]),(7,7,3))
                self.assertEqual((row["old_kept"],row["new_kept"],row["new_tn"],row["new_tp"]),(10,6,4,3))
                for k in ("lostAnswers","lostRequired","new_guardFailures","old_guardFailures",
                          "new_unknown","new_wrong","missing","new_fp","new_fn"):
                    self.assertEqual(row[k],0)
