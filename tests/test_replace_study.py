from unittest import TestCase

from evaluation.quality import layers, replace_study as study


class ReplacementStudy(TestCase):
    def test_frozen_observations(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (180, 180, 0))
        for name, count in study.study.counts.items():
            for data in result[name]["splits"].values():
                n = count // 6
                self.assertEqual((data["exact"], data["tp"], data["tn"], data["guards"]), (2*n, n, n, n))
                self.assertEqual(data["selected"], 2*n)
                self.assertFalse(sum(data[k] for k in ("missing", "wrong", "fp", "fn", "unknown", "guardFailures")))

    def test_independent_layers(self):
        cells = {key for key, items in layers.entries().items() if any(row["report"] == "replace.md" for row in items)}
        self.assertEqual(cells, {(study.MODELS[c["model"]], c["language"]) for c in study.replace_cases.cases()})
        self.assertEqual(len(cells), 15)
