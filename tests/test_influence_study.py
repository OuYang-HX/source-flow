from unittest import TestCase

from evaluation.quality import influence_study as study


class PairedWorlds(TestCase):
    def test_exact_witnesses_and_unknowns(self):
        result = study.observations()
        for key, tp, tn, unknown in (("truth", 66, 66, 22), ("symbol", 140, 196, 168)):
            group = result[key]
            scores = group["total"]
            self.assertEqual((scores["tp"], scores["tn"], scores["guards"]), (tp, tn, unknown))
            self.assertEqual((scores["selected"], scores["exact"]), (tp + unknown, tp + tn))
            self.assertFalse(sum(scores[n] for n in ("fp", "fn", "wrong", "missing", "unknown", "guardFailures")))
            for split in group["splits"].values():
                self.assertEqual((split["exact"], split["guards"]), ((tp + tn)//2, unknown//2))
        self.assertEqual(len(result["truth"]["cells"]), 11)
        self.assertEqual(len(result["symbol"]["cells"]), 7)
