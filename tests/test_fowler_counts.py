from unittest import TestCase

from evaluation.quality import fowler_counts as study


class CountedGrammarComparison(TestCase):
    def test_unchanged_denominators_and_prior_answers(self):
        scores=study.observations()
        b=scores["after"]["total"]
        self.assertEqual((b["tp"],b["tn"],b["eligible"],b["unknown_yes"]),(217,17,243,9))
        self.assertFalse(b["fp"]+b["fn"]+b["unknown_no"])
        for split, gained in (("total",79),("calibration",51),("heldout",28)):
            self.assertEqual(dict(scores["changes"][split]),{"gained":gained})
            for key in ("total","positive","negative","partial","options"):
                self.assertEqual(scores["after"][split][key],scores["before"][split][key])
