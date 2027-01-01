from unittest import TestCase

from evaluation.quality import inequalities_study as study, layers


class DrawingConstraints(TestCase):
    def test_platform_receipts(self):
        from evaluation.quality.scaling import read
        linux = read(study.ROOT / "checks.json")
        windows = read(study.ROOT / "windows.json")
        for key in ("registration", "raw", "scores", "engine"):
            self.assertEqual(linux[key], windows[key])

    def test_frozen_roles_and_separate_ranges(self):
        results = study.observations()
        total = results["scan"]["totals"]
        self.assertEqual(tuple(total[k] for k in ("candidates", "reached", "keptOutside", "keptAll")),
                         (1200, 800, 400, 880))
        entries = layers.entries()
        for model, cwe in study.MODELS.items():
            cells = results[model]["cells"]
            self.assertEqual(len(cells), 10)
            for lang, scores in cells.items():
                included = lang in ("c", "cpp") or (lang == "go" and model == "sample")
                self.assertEqual(included, any(row["report"] == "inequalities.md"
                                               for row in entries[cwe, lang]))
                for split in ("calibration", "heldout"):
                    row = scores[split]
                    self.assertEqual((row["tp"], row["tn"], row["guards"], row["exact"], row["selected"]),
                                     (2, 2, 1, 4, 3))
                    self.assertFalse(sum(row[k] for k in ("unknown", "wrong", "guardFailures", "fn", "fp", "missing")))
        for split, kept in (("calibration", 100), ("heldout", 140)):
            t = results["additional"][split]
            self.assertEqual((t["tp"], t["fp"], t["fn"], t["tn"]), (160, kept, 0, 160-kept))
