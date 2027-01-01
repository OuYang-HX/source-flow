from unittest import TestCase

from evaluation.quality import layers, structure_study as study


class StructureInputs(TestCase):
    def test_fixed_receipts_and_actual_pages(self):
        result = study.observations()
        total = result["scan"]["totals"]
        self.assertEqual((total["inputs"], total["reached"], total["unlabelled"]), (840, 840, 112))
        for name in study.MODELS:
            for data in result[name]["splits"].values():
                self.assertEqual((data["exact"], data["tp"], data["tn"], data["guards"]), (28, 14, 14, 14))
                self.assertEqual(data["selected"], 28)
                self.assertFalse(sum(data[k] for k in ("missing", "wrong", "fp", "fn", "unknown", "guardFailures")))

    def test_only_directly_observed_syntax(self):
        entries = {key for key, items in layers.entries().items() if any(
            row["report"] == "structure.md" for row in items)}
        self.assertEqual(entries, {(n, lang) for n in study.MODELS.values()
                                   for lang in study.separator_cases._SUFFIX})
        self.assertNotIn((140, "java"), entries)
