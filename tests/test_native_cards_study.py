from unittest import TestCase

from evaluation.quality import native_cards_study as study, layers


class NativeCardsStudy(TestCase):
    def test_registered_output_masks(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (144, 144, 117))
        for model in study.MODELS:
            for split in result[model]["splits"].values():
                self.assertEqual((split["exact"], split["guards"], split["selected"]), (12, 6, 12))
                self.assertEqual((split["tp"], split["tn"]), (6, 6))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))

    def test_scoped_classroom_results(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "native_cards.md" for r in entries)},
                         {(n, lang) for n in (209, 210, 215, 359) for lang in ('c', 'cpp', 'rust')})
