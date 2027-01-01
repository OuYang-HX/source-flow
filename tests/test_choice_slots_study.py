from unittest import TestCase

from evaluation.quality import choice_slots_study as study, layers


class ChoiceSlotStudy(TestCase):
    def test_registered_output_masks(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (120, 120, 30))
        for model in study.MODELS:
            for split in result[model]["splits"].values():
                self.assertEqual((split["exact"], split["guards"], split["selected"]), (40, 20, 40))
                self.assertEqual((split["tp"], split["tn"]), (20, 20))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))

    def test_cross_platform_pr_receipts(self):
        from evaluation.quality import choice_slots_pr as pr
        first, second = [study.read(study.ROOT / (name + ".json")) for name in ("linux", "windows")]
        self.assertEqual([first["os"], second["os"]], ["Linux", "Windows"])
        self.assertEqual(first["engine"], study.read(study.ROOT / "checks.json")["engine"])
        self.assertEqual(first["benchmark"], study.digest(study.Path(pr.__file__)))
        self.assertEqual(first["cases"], study.register()["cases"])
        for key in ("engine", "benchmark", "cases", "explicit", "conditions"):
            self.assertEqual(first[key], second[key])
        self.assertEqual(first["explicit"]["selected"], 120)
        self.assertEqual(first["conditions"]["byLabel"], {"present": 40, "unknown": 40})
        for receipt in (first, second):
            for rows in receipt["samples"].values():
                self.assertEqual(len(rows), 3)
                self.assertTrue(all(len(row) == 2 and min(row) > 0 for row in rows))

    def test_scoped_classroom_results(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "choice_slots.md" for r in entries)},
                         {(n, lang) for n in (204,) for lang in study.helper_local_cases._EXTENSIONS})
