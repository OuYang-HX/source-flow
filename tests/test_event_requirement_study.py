from unittest import TestCase

from evaluation.quality import event_requirement_study as study
from evaluation.quality.scaling import read


class EventRequirementStudy(TestCase):
    def test_replay_every_public_queue_and_all_terminal_states(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["unlabelled"],hits["keptAll"]),
                         (4150,1080,3070,3790))
        for model in study.MODELS:
            for split in scores[model]["splits"].values():
                self.assertEqual((split["exact"],split["guards"],split["guardFailures"]),(40,20,0))
                self.assertEqual((split["tp"],split["fp"],split["fn"],split["tn"]),(20,0,0,20))
        layer = read(study.ROOT/"layer.json")
        self.assertEqual(len(layer),90)
        self.assertEqual({r["cwe"] for r in layer},set(study.MODELS.values()))
        self.assertEqual({r["language"] for r in layer},set(study.gouache_cases._HEADERS))
