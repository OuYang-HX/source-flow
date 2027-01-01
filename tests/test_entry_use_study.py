from unittest import TestCase

from evaluation.quality import entry_use_study as study, layers


class EntryUseStudy(TestCase):
    def test_roles_and_all_other_hits(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [216,96,120,184])
        index = layers.entries()
        for role,cwe in study.MODELS.items():
            for part in scores[role]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(4,2,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(2,2,0,0,0))
            row, = [r for r in index[cwe,"java"] if r["report"]=="entry_use.md"]
            self.assertEqual((row["inputs"],row["exact"],row["guards"],row["previous"]),(12,8,4,"open"))
