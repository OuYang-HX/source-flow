from unittest import TestCase

from evaluation.quality import guard_words_study as study
from evaluation.quality.scaling import read


class GuardWordsStudy(TestCase):
    def test_frozen_guards_and_queue(self):
        obs = study.observations()
        hits = obs["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["unlabelled"],hits["keptAll"]),
                         (739,336,403,627))
        for name in study.MODELS:
            for s in obs[name]["splits"].values():
                self.assertEqual((s["exact"],s["guards"],s["guardFailures"]),(28,14,0))
                self.assertEqual((s["tp"],s["tn"],s["fp"],s["fn"]),(14,14,0,0))
        layer = read(study.ROOT/"layer.json")
        self.assertEqual({(r["language"],r["cwe"]) for r in layer},
                         {(lang,n) for lang in study.LANGS for n in study.MODELS.values()})
