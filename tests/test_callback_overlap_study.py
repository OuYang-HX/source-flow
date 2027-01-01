from unittest import TestCase
from evaluation.quality import callback_overlap_study as study, layers


class CallbackOverlapStudy(TestCase):
    def test_input_partitions_and_languages(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[4470,400,4070,4310])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(80,20,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(40,40,0,0,0))
        rows = [r for group in layers.entries().values() for r in group if r["report"]=="callback_overlap.md"]
        self.assertEqual({r["language"] for r in rows if r["cwe"]==432},{"c","cpp"})
        self.assertEqual({r["language"] for r in rows if r["cwe"]==366},{"java","c","cpp","rust","go","python"})
