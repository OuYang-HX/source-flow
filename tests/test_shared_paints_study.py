from unittest import TestCase

from evaluation.quality import layers, shared_paints_study as study


class SharedPaintsStudy(TestCase):
    def test_registered_tasks_and_extra_sites(self):
        scores = study.observations()
        evidence = layers.entries()
        for model, cwe in study.MODELS.items():
            record = scores[model]
            count = record["scan"]["totals"]
            extra = 21 if model == "argument" else 0
            self.assertEqual((count["complete"], count["keptOutside"], count["keptAll"]), (84, extra, extra+56))
            self.assertEqual(len(record[model]["cells"]), 7)
            for lang, partitions in record[model]["cells"].items():
                self.assertTrue(any(row["fact"] == "object_sharing" for row in evidence[cwe, lang]))
                for split in ("calibration", "heldout"):
                    row = partitions[split]
                    self.assertEqual((row["exact"], row["tp"], row["tn"], row["guards"], row["selected"]),
                                     (4, 2, 2, 2, 4))
                    self.assertFalse(sum(row[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))
