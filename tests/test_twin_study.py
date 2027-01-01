from unittest import TestCase

from evaluation.quality import twin_study as study, if_outcomes


class OutcomePanels(TestCase):
    def test_all_calls_including_unlabelled(self):
        scores = study.observations()
        self.assertEqual(scores["additional"], {"tp": 80, "fp": 60, "tn": 20})
        t = scores["scan"]["totals"]
        self.assertEqual((t["candidates"], t["reached"], t["keptOutside"], t["keptAll"]), (380, 240, 140, 300))
        for model in study.MODELS:
            self.assertEqual(len(scores[model]["cells"]), 10)
            for cell in scores[model]["cells"].values():
                for split in ("calibration", "heldout"):
                    c = cell[split]
                    self.assertEqual((c["tp"], c["tn"], c["guards"], c["exact"], c["selected"]), (2, 2, 2, 4, 4))
                    self.assertFalse(sum(c[k] for k in ("missing", "wrong", "unknown", "fn", "fp", "guardFailures")))

    def test_same_public_inputs_and_observation_masks(self):
        result = if_outcomes.observations()
        counts = result["counts"]
        self.assertEqual((counts["calls"], counts["merged"], counts["pairs"], counts["conflicts"], counts["lost"]),
                         (11, 1, 2, 0, 0))
        for group, kept, fp in (("prior", 6, 2), ("outcomes", 4, 0)):
            scores = result[group]
            self.assertEqual(scores["heldout"]["inputs"], 1)
            row = scores["total"]
            self.assertEqual([row[k] for k in ("inputs", "tp", "fp", "fn", "selected")], [10, 4, fp, 0, kept])
        self.assertEqual(result["prior"]["heldout"], result["outcomes"]["heldout"])
