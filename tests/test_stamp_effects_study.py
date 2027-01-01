from unittest import TestCase

from evaluation.quality import stamp_effects_study as study, layers, if_writes


class StampEffectsStudy(TestCase):
    def test_same_selection_both_contracts(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (252, 252, 378))
        for model in study.MODELS:
            for name, split in result[model]["splits"].items():
                self.assertEqual((split["exact"], split["guards"], split["selected"]), (28, 14, 28))
                self.assertEqual((split["tp"], split["tn"]), (14, 14))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))
                before = result["before"][model]["splits"][name]
                self.assertEqual((before["unknown"], before["selected"]), (28, 42))

    def test_qualified_classroom_coverage(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "stamp_effects.md" for r in entries)},
                         {(cwe, c["language"]) for cwe in (348, 349, 488) for c in study.tasks().values()})

    def test_public_return_scope_stays_separate(self):
        results = if_writes.observations()
        self.assertEqual(results["change"]["unknown/present"], 1)
        self.assertEqual(results["disagreements"], {"before":1, "fields":0})
        for mode, unknown in (("before", 12), ("combined", 11)):
            row = results["scores"][mode]["total"]
            self.assertEqual((row["inputs"], row["located"], row["selected"], row["unknown"]),
                             (22, 19, 17, unknown))
            self.assertEqual((row["tp"], row["fp"], row["tn"], row["fn"]), (9, 8, 5, 0))
