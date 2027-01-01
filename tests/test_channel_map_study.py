from unittest import TestCase

from evaluation.quality import channel_map_study as study, layers


class ChannelMapStudy(TestCase):
    def test_registered_output_masks(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (360, 360, 210))
        for model in study.MODELS:
            for split in result[model]["splits"].values():
                self.assertEqual((split["exact"], split["guards"], split["selected"]), (40, 20, 40))
                self.assertEqual((split["tp"], split["tn"]), (20, 20))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))

    def test_scoped_classroom_results(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "channel_map.md" for r in entries)},
                         {(n, lang) for n in (213, 497, 1295) for lang in study.helper_local_cases._EXTENSIONS})
