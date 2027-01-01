from unittest import TestCase

from evaluation.quality import repaint_study as study, layers


class RepaintStudy(TestCase):
    def test_aligned_calls_and_replayed_tables(self):
        hits = None
        for after, path in ((False, study.ROOT.parent / "repaint_before"), (True, study.ROOT)):
            results = study.observations(path)
            checks = study.read(path / "checks.json")
            raw = study.branch_probe.load(path / "replies.json.gz", checks["raw"])
            if after:
                self.assertEqual(hits, raw["hits"])
                self.assertNotIn("locate", checks["timesNs"])
            hits = raw["hits"]
            scan = results["scan"]["totals"]
            self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (240, 240, 40))
            for model in study.MODELS:
                for group in results[model]["splits"].values():
                    self.assertEqual((group["regular"], group["guards"], group["tp"]), (40, 20, 20))
                    self.assertEqual((group["selected"], group["unknown"], group["fp"], group["exact"]),
                                     (40, 0, 0, 40) if after else (60, 40, 20, 0))
                    self.assertFalse(sum(group[k] for k in ("fn", "wrong", "guardFailures", "missing")))

    def test_only_conditional_evidence(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "repaint.md" for r in entries)},
                         {(n, lang) for n in (203, 207) for lang in study.helper_local_cases._EXTENSIONS})
