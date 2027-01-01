from unittest import TestCase

from evaluation.quality import if_indexed as trial


class IndexedReplay(TestCase):
    def test_same_anchors_and_unknowns_are_accounted_for(self):
        result = trial.observations()
        self.assertEqual(result["delta"], {"absent/absent": 3, "present/present": 5, "unknown/unknown": 9,
                                           "unknown/absent": 1, "unknown/present": 1})
        scores = result["scores"]
        for arm, expected in (("prior", (18, 9, 6, 8, 1)), ("indexed", (18, 9, 5, 7, 2)),
                              ("combined", (17, 8, 5, 7, 1))):
            t = scores[arm]["total"]
            self.assertEqual((t["inputs"], t["located"], t["tp"], t["fn"]), (22, 19, 9, 0))
            self.assertEqual((t["selected"], t["fp"], t["unknownPositive"], t["unknownNegative"],
                              t["positiveOnNegative"]), expected)
        self.assertEqual(scores["combined"]["heldout"], scores["prior"]["heldout"])
