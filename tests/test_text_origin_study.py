"""Protect the earlier engine's complete output and both review queues."""
from unittest import TestCase

from evaluation.quality import text_origin_study as study


class TextOriginResults(TestCase):
    def test_paired_outputs(self):
        result = study.observations()
        packet = study.branch_probe.load(study.ROOT / "replies.json.gz",
                                        study.read(study.ROOT / "checks.json")["raw"])
        baseline = dict(hits=packet["hits"], answers={k:v["prior"] for k,v in packet["answers"].items()})
        self.assertEqual(study.atlas._hash(baseline),
                         "91e2efca0c86710d17a2cdaa8f56d0a6f3f444ac9281d4abee1689277de42315")
        self.assertEqual(result["scan"]["totals"], dict(candidates=336, unlabelled=196, reached=140, inputs=140))
        totals = result["total"]
        self.assertEqual((totals["prior_kept"],totals["text_kept"]), (105,84))
        self.assertEqual((totals["prior_sent"],totals["text_sent"]), (113735,93015))
        self.assertEqual((totals["prior_exact"],totals["text_exact"]), (70,98))
        self.assertEqual(len(result["cells"]), 7)
        for groups in result["cells"].values():
            self.assertEqual(set(groups), {"calibration","holdout"})
            for row in groups.values():
                self.assertEqual((row["text_exact"],row["text_tn"],row["text_tp"],row["guards"]),(7,4,3,3))
                for k in ("text_guardFailures", "prior_guardFailures", "lostAnswers", "lostRequired",
                          "text_wrong", "missing", "text_unknown", "text_fp", "text_fn"):
                    self.assertEqual(row[k],0,k)
