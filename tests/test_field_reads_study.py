from unittest import TestCase

from evaluation.quality import field_reads_study as study, layers


class FieldReadStudy(TestCase):
    def test_registered_output_masks(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (168, 168, 56))
        for model in study.MODELS:
            for split in result[model]["splits"].values():
                self.assertEqual((split["exact"], split["guards"], split["selected"]), (28, 14, 28))
                self.assertEqual((split["tp"], split["tn"]), (14, 14))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))

    def test_scoped_classroom_results(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "field_reads.md" for r in entries)},
                         {(study.MODELS[c["model"]], c["language"]) for c in study.tasks().values()})
