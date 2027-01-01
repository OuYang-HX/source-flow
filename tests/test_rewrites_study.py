"""Review counts from the immutable classroom and UCD panels."""
from unittest import TestCase

from evaluation.quality import layers, normal_form_study as ucd, rewrites_study as study


class RewritePanels(TestCase):
    def test_each_contract_and_language_pair(self):
        result = study.observations()
        self.assertEqual(dict(result["scan"]["totals"]),
                         dict(inputs=1188, reached=1188, candidates=1368, unlabelled=180))
        self.assertEqual(len(study.MODELS),9)
        for model in study.MODELS:
            lanes = result[model]["cells"]
            self.assertEqual(len(lanes),11)
            for groups in lanes.values():
                self.assertEqual(set(groups),{"calibration","heldout"})
                for counts in groups.values():
                    self.assertEqual([counts[k] for k in ("exact","tp","tn","guards","selected")],
                                     [5,3,2,1,4])
                    for k in ("missing","fp","fn","guardFailures","unknown","wrong"):
                        self.assertEqual(counts[k],0)
        self.assertEqual(sum(any(r["report"]=="rewrites.md" for r in values)
                             for values in layers.entries().values()),99)

    def test_ucd_source_column_and_rejections(self):
        local = ucd.read(ucd.ROOT/"checks.json")
        windows = ucd.read(ucd.ROOT/"windows.json")
        self.assertEqual(dict(local,timesNs=windows["timesNs"]), windows)
        self.assertGreater(windows["timesNs"]["decide"],0)
        r = ucd.observations()
        self.assertEqual(len(r["languages"]),11)
        self.assertEqual([r["forms"][k]["rawEqual"] for k in ucd.FORMS],[16095,3885,12287,89])
        for k in ucd.FORMS:
            self.assertEqual(r["forms"][k]["exact"],19074)
        self.assertEqual(r["total"]["positions"],76296)
        for k in ("miss","falseAccept","unknown","inconsistent"):
            self.assertEqual(r["total"][k],0)
