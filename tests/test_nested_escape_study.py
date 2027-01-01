from unittest import TestCase

from evaluation.quality import nested_escape_study as study, layers


class NestedEscapeStudy(TestCase):
    def test_replay_every_entry_and_origin(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["unlabelled"],hits["keptAll"]),
                         (394,140,254,338))
        for model,width in (("origin",6),("boundary",1)):
            for split in scores[model]["splits"].values():
                self.assertEqual((split["exact"],split["guards"],split["guardFailures"]),(8*width,2*width,0))
                self.assertEqual((split["tp"],split["tn"],split["fp"],split["fn"]),(4*width,4*width,0,0))
        supplement = [row for rs in layers.entries().values() for row in rs
                      if row["report"]=="nested_escape.md"]
        self.assertEqual(len(supplement),7)
        self.assertEqual({row["language"] for row in supplement if row["cwe"]==600},{"java"})
