from unittest import TestCase
from evaluation.quality import keyed_protocol_study as study, layers


class KeyedProtocolStudy(TestCase):
    def test_complete_key_state_masks(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[2420,400,2020,2260])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(80,20,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(40,40,0,0,0))
        rows = [r for group in layers.entries().values() for r in group if r["report"]=="keyed_protocol.md"]
        self.assertEqual({r["language"] for r in rows if r["cwe"]==414},set(study.LANGS))
