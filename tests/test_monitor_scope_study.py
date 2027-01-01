from unittest import TestCase

from evaluation.quality import layers, monitor_scope_study as study


class MonitorPanel(TestCase):
    def test_whole_writer_population(self):
        evidence = layers.entries()
        scores = study.observations()
        scan = scores["scan"]["totals"]
        self.assertEqual(tuple(scan[k] for k in ("candidates", "reached", "keptOutside", "keptAll")), (75, 60, 15, 55))
        for model, cwe in study.MODELS.items():
            self.assertTrue(any(row["contract"] == dict(model=model) for row in evidence[cwe, "java"]))
            for split in ("calibration", "heldout"):
                t = scores[model]["splits"][split]
                self.assertEqual((t["exact"], t["tp"], t["tn"], t["guards"], t["selected"]), (4, 2, 2, 2, 4))
                self.assertFalse(sum(t[k] for k in ("missing", "wrong", "unknown", "fn", "fp", "guardFailures")))
