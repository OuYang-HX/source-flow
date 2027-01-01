from unittest import TestCase
from evaluation.quality import open_words_study as study
from evaluation.quality.scaling import read


class OpenWordsStudy(TestCase):
    def test_registered_positions_retention_and_evidence(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["unlabelled"],hits["keptAll"]),
                         (1260,480,780,1100))
        for model in study.MODELS:
            for s in scores[model]["splits"].values():
                self.assertEqual((s["exact"],s["guards"],s["guardFailures"]),(40,20,0))
                self.assertEqual((s["tp"],s["fp"],s["fn"],s["tn"]),(20,0,0,20))
        layer = read(study.ROOT/"layer.json")
        self.assertEqual(len(layer),40)
        self.assertEqual({(r["language"],r["cwe"]) for r in layer},
                         {(lang,n) for lang in study.syntax._EXTENSIONS for n in study.MODELS.values()})
