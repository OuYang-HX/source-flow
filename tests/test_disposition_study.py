from unittest import TestCase

from evaluation.quality import disposition_study as study, layers


class WholeCalls(TestCase):
    def test_separate_splits_and_replay(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (600, 600, 2350))
        for model in study.MODELS:
            for counts in result[model]["splits"].values():
                self.assertEqual((counts["tp"], counts["tn"], counts["guards"]), (20, 20, 20))
                self.assertEqual((counts["exact"], counts["selected"]), (40, 40))
                self.assertFalse(sum(counts[k] for k in ("missing", "wrong", "unknown", "guardFailures", "fp", "fn")))

    def test_only_published_analogies(self):
        seen = {key for key, rows in layers.entries().items() if any(
            r["report"] == "disposition.md" for r in rows)}
        self.assertEqual(seen, {(n, lang) for n in (401, 415, 762) for lang in ("c", "cpp")} |
                         {(n, lang) for n in (226, 1325) for lang in study.helper_local_cases._EXTENSIONS})
