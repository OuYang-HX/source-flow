from unittest import TestCase

from evaluation.quality import layers, split_handles_study as study


class SplitHandlesStudy(TestCase):
    def test_frozen_states_by_input_and_selected_identity(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["reached"], scan["unlabelled"]), (480, 1620))
        for model in study.MODELS:
            old = result[model]["previous"]
            self.assertEqual((old["unknown"], old["selected"]), (80, 120))
            for group in result[model]["splits"].values():
                self.assertEqual((group["tp"], group["tn"], group["guards"]), (20, 20, 20))
                self.assertEqual((group["exact"], group["selected"]), (40, 40))
                self.assertFalse(sum(group[k] for k in (
                    "missing", "wrong", "unknown", "fp", "fn", "guardFailures")))

    def test_only_registered_conditional_facts(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "split_handles.md" for r in entries)},
                         {(cwe, lang) for cwe in (174, 1465, 1072, 1088)
                          for lang in study.helper_local_cases._EXTENSIONS})
