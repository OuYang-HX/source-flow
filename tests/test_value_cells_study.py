from unittest import TestCase

from evaluation.quality import value_cells_study as study, layers


class ValueCellsStudy(TestCase):
    def test_registered_output_masks(self):
        result = study.observations()
        for rule in study.SELECTOR.split(b"---\n"):
            self.assertIn(rule, study.calls.SELECTOR.split(b"---\n"))
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (48, 48, 0))
        for model in study.MODELS:
            for split in result[model]["splits"].values():
                self.assertEqual((split["exact"], split["guards"], split["selected"]), (16, 8, 16))
                self.assertEqual((split["tp"], split["tn"]), (8, 8))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))

    def test_scoped_classroom_results(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "value_cells.md" for r in entries)},
                         {(212, c["language"]) for c in study.tasks().values()})
