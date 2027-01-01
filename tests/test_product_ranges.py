from unittest import TestCase
from evaluation.quality import product_ranges_study as study
from evaluation.quality.scaling import read


class ProductRangeStudy(TestCase):
    def test_hand_extrema_and_every_review_record(self):
        scores = study.observations()
        baseline = scores["additional"]
        self.assertEqual((baseline["prior"]["unknown"],baseline["prior"]["fp"]),(320,160))
        self.assertEqual((baseline["totals"]["keptAll"],scores["scan"]["totals"]["keptAll"]),(570,410))
        self.assertEqual(baseline["correlated"],150)
        for key in study.MODELS:
            for s in scores[key]["splits"].values():
                self.assertEqual((s["exact"],s["guards"],s["guardFailures"]),(40,20,0))
                self.assertEqual((s["tp"],s["fp"],s["fn"],s["tn"]),(20,0,0,20))
        layer = read(study.ROOT/"layer.json")
        self.assertEqual({(r["language"],r["cwe"]) for r in layer},
                         {(lang,n) for lang in ("c","cpp") for n in study.MODELS.values()})
