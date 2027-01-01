from unittest import TestCase

from evaluation.quality import exact_receiver_study as study


class ExactReceiverStudy(TestCase):
    def test_replay_keeps_all_dispatch_exclusions(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["keptOutside"],hits["keptAll"]),
                         (312,104,208,296))
        for group in scores["caption"]["splits"].values():
            self.assertEqual((group["exact"],group["unknown"],group["guards"],group["guardFailures"]),
                             (16,0,36,0))
            self.assertEqual((group["tp"],group["tn"],group["fp"],group["fn"]),(8,8,0,0))
        self.assertEqual(study.trial.layer(scores).strip(),b"[]")
