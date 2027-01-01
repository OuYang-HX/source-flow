from unittest import TestCase
from evaluation.quality import view_frames_study as study


class ViewFrameLabels(TestCase):
    def test_complete_frozen_drawings(self):
        by_model = study.observations()
        totals = by_model["scan"]["totals"]
        self.assertEqual((totals["candidates"],totals["reached"],totals["unlabelled"]),(3380,720,2660))
        for model in study.MODELS:
            for split in by_model[model]["splits"].values():
                self.assertEqual((split["exact"],split["guards"],split["guardFailures"]),(40,20,0))
                self.assertEqual((split["tp"],split["fp"],split["fn"],split["tn"]),(20,0,0,20))
        proof = study.read(study.ROOT/"layer.json")
        self.assertEqual(len(proof),10)
        self.assertEqual({r["language"] for r in proof},{"c","cpp"})
        self.assertEqual({r["cwe"] for r in proof},set(study.MODELS.values()))
