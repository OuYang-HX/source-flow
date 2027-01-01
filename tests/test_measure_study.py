"""Cheap offline regrading. No grammar builds, scans, corpus downloads or target execution."""
from unittest import TestCase

from evaluation.quality import catalog, gaps, layers, measure_study as study


class MeasureStudy(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = study.observations()

    def test_measures(self):
        for metric in study.METRICS:
            report = self.data[metric]
            self.assertEqual(len(report["cells"]), 11)
            for split in report["splits"].values():
                self.assertEqual([split[k] for k in ("inputs", "regular", "exact", "unknown", "wrong",
                                                     "guards", "refused", "guardFailures", "missing")],
                                 [88, 66, 66, 0, 0, 22, 22, 0, 0])
                self.assertEqual((split["baseline"], split["selected"]), (88, 55))

    def test_protection_and_regular_refusals_are_separate(self):
        example = dict(group="regular", expected="over-limit", counts={"complexity": 5})
        miss = study.grade(example, False, None)
        self.assertEqual((miss["missing"], miss["fn"], miss["baseline_fn"]), (1, 1, 1))
        unknown = study.grade(example, True, None)
        self.assertEqual((unknown["tp"], unknown["unknown"], unknown["exact"]), (1, 1, 0))
        wrong = study.grade(example, True, dict(comparison="over-limit", complexity=6))
        self.assertEqual((wrong["tp"], wrong["wrong"], wrong["exact"]), (1, 1, 0))
        guard = study.grade(dict(group="protection"), True, dict(comparison="over-limit"))
        self.assertEqual((guard["selected"], guard["guardFailures"]), (1, 1))

    def test_queue_replay(self):
        for question, same, unknown in (("boolean-change", 132, 66), ("text-change", 60, 24)):
            row = self.data[question]["total"]
            self.assertEqual((row["deferred"], row["tp"], row["guards"]), (same, same, unknown))
            self.assertEqual(row["fp"] + row["fn"] + row["guardFailures"], 0)
            self.assertEqual(row["selected"], row["tp"] + unknown)
            self.assertLess(row["nonemptyBytes"], row["queueBytes"])
            self.assertLess(row["queueBytes"], row["plainBytes"])

    def test_evidence_is_additive(self):
        self.assertEqual(layers.measures(study.ROOT), (study.ROOT / "layer.json").read_bytes())
        layers_data = layers.entries()
        self.assertEqual(set(k for k in layers_data if k[0] in (1121, 1122)),
                         {(n, lang) for lang in catalog.GRAMMARS for n in (1121, 1122)})
        for fact in (f for group in layers_data.values() for f in group):
            for field in ("report", "raw", "selector"):
                self.assertTrue((layers.BASE / fact[field]).is_file())
        pair = catalog.lookup(1122, "python")
        self.assertEqual(pair["exerciseStatus"], "pair")
        self.assertTrue(pair["rules"])
        self.assertEqual(pair["additionalFacts"][0]["kind"], "binary_operator")
        cells, totals = layers.assemble()
        detail = gaps.select(cells, 1122, "python")[0]
        self.assertEqual(detail["evidence"]["additionalFacts"], pair["additionalFacts"])
        view = layers.summary(cells, totals)
        self.assertEqual(sum(view["strongestEvidence"]["cells"].values()), 957 * 11)
        self.assertGreaterEqual(view["strongestEvidence"]["supplemented"], 22)
