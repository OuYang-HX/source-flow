from unittest import TestCase

from evaluation.quality import lineage_windows as study


class WindowDelta(TestCase):
    def test_new_answers_including_disagreements(self):
        result = study.observations()
        self.assertEqual(result["changedSolved"], [])
        self.assertEqual(result["transitions"]["total"],
                         {"exact-exact": 61, "wrong-wrong": 1, "unknown-exact": 10,
                          "unknown-wrong": 3, "unknown-unknown": 30})
        self.assertEqual(result["transitions"]["heldout"],
                         {"exact-exact": 14, "unknown-exact": 2, "unknown-wrong": 1, "unknown-unknown": 8})
        self.assertEqual([result["after"]["total"][k] for k in ("tp", "fp", "fn", "unresolved")],
                         [127, 4, 6, 52])
