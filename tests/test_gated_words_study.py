from unittest import TestCase

from evaluation.quality import gated_words_study as study


class GatedWordCorpus(TestCase):
    def test_frozen_grading_includes_instance_methods(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["keptOutside"],hits["keptAll"]),
                         (360,140,220,312))
        for split in scores["caption"]["splits"].values():
            self.assertEqual((split["exact"],split["unknown"],split["guards"],split["guardFailures"]),
                             (48,8,14,0))
            self.assertEqual((split["tp"],split["tn"],split["fp"],split["fn"],split["wrong"]),(28,24,4,0,0))
        self.assertTrue(all(g["unknown"]==8 for g in scores["caption"]["cells"]["java"].values()))
        self.assertEqual(study.trial.layer(scores).strip(),b"[]")
