from unittest import TestCase
from evaluation.quality import strip_loop_study as study
from evaluation.quality.scaling import read


class StripStudy(TestCase):
    def test_each_count_vector_and_all_unsupported_inputs(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["reached"],hits["candidates"],hits["keptAll"]),(480,480,320))
        for model in study.MODELS:
            for group in scores[model]["splits"].values():
                self.assertEqual((group["exact"],group["guards"],group["guardFailures"]),(40,20,0))
                self.assertEqual((group["tp"],group["tn"],group["fp"],group["fn"]),(20,20,0,0))
        self.assertEqual(len(read(study.ROOT/"layer.json")),36)
