from unittest import TestCase

from evaluation.quality import boolean_descent_study as study
from evaluation.quality.scaling import read


class DescentStudy(TestCase):
    def test_replay_hand_traces_and_unresolved_calls(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["unlabelled"],hits["keptAll"]),
                         (410,160,250,350))
        for split in scores["recursion"]["splits"].values():
            self.assertEqual((split["exact"],split["guards"],split["guardFailures"]),(60,20,0))
            self.assertEqual((split["tp"],split["fp"],split["fn"],split["tn"]),(30,0,0,30))
        layer = read(study.ROOT/"layer.json")
        self.assertEqual({(r["cwe"],r["language"]) for r in layer},
                         {(674,lang) for lang in study.syntax.gouache_cases._HEADERS})
