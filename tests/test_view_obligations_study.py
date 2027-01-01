from unittest import TestCase

from evaluation.quality import view_obligations_study as study


class ViewCohortStudy(TestCase):
    def test_all_sets_witnesses_and_unlabelled_positions(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["unlabelled"],hits["keptAll"]),
                         (1470,240,1230,1390))
        for model in study.MODELS:
            for split in scores[model]["splits"].values():
                self.assertEqual((split["exact"],split["guards"],split["guardFailures"]),(40,20,0))
                self.assertEqual((split["tp"],split["fp"],split["fn"],split["tn"]),(20,0,0,20))
        self.assertEqual(len(scores["live-views"]["cells"]),10)
