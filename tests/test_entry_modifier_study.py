from unittest import TestCase
from evaluation.quality import entry_modifier_study as study, layers


class EntryModifierStudy(TestCase):
    def test_source_declarations_and_exclusions(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[86,36,50,74])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(6,3,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(3,3,0,0,0))
        row, = [r for group in layers.entries().values() for r in group if r["report"]=="entry_modifier.md"]
        self.assertEqual((row["cwe"],row["language"],row["contract"]["modifier"]),(111,"java","native"))
