from collections import Counter
from unittest import TestCase

from evaluation.quality import routed_baseline, routed_text_study as study
from evaluation.quality.scaling import read


class ConditionalColumns(TestCase):
    def test_previous_queue_and_correlated_column_reports(self):
        baseline = routed_baseline.summary(read(study.ROOT/"baseline.json"))
        self.assertEqual((baseline["tp"],baseline["fp"],baseline["unknown"],baseline["guardDeferred"]),
                         (240,240,288,0))
        first = study.observations(study.ROOT/"initial")
        prior = sum((first[key]["total"] for key in study.MODELS),Counter())
        self.assertEqual((prior["exact"],prior["unknown"],prior["fp"],prior["fn"]),(336,144,72,0))
        result = study.observations()
        hits = result["scan"]["totals"]
        self.assertEqual((hits["reached"],hits["keptOutside"],hits["keptAll"]),(720,3410,3890))
        for key in study.MODELS:
            for split in result[key]["splits"].values():
                self.assertEqual((split["tp"],split["fp"],split["fn"],split["tn"]),(20,0,0,20))
                self.assertEqual((split["exact"],split["guards"],split["guardFailures"]),(40,20,0))
        layer = read(study.ROOT/"layer.json")
        self.assertEqual({(r["language"],r["cwe"]) for r in layer},
                         {(l,n) for l in study.syntax._EXTENSIONS for n in study.MODELS.values()})
