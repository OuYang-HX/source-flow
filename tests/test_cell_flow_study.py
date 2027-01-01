from unittest import TestCase

from evaluation.quality import cell_flow_study as study, layers


class CellFlowStudy(TestCase):
    def test_registered_output_masks(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (72, 72, 12))
        for model in study.MODELS:
            for split in result[model]["splits"].values():
                self.assertEqual((split["exact"], split["guards"], split["selected"]), (24, 12, 24))
                self.assertEqual((split["tp"], split["tn"]), (12, 12))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))

    def test_scoped_classroom_results(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "cell_flow.md" for r in entries)},
                         {(212, c["language"]) for c in study.tasks().values()})
