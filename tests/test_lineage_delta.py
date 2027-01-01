from unittest import TestCase

from evaluation.quality import lineage_delta as study


class LineageTransitions(TestCase):
    def test_all_prior_sites_are_accounted_for(self):
        result = study.observations()
        self.assertEqual(result["transitions"]["total"],
                         {"exact-exact":47, "unknown-exact":14, "unknown-wrong":1, "unknown-unknown":43})
        self.assertEqual(result["transitions"]["heldout"],
                         {"exact-exact":11, "unknown-exact":3, "unknown-unknown":11})
        all_rows = result["after"]["total"]
        self.assertEqual([all_rows[k] for k in ("tp", "fp", "fn", "unresolved")], [99, 2, 2, 84])

    def test_recompute_retains_drops(self):
        packet = study.seed()
        answers = dict(packet["answers"])
        key = next(k for k, row in answers.items() if row["status"] == "solved")
        answers[key] = dict(status="unsupported", actual=[])
        totals = study.compare(packet, answers)["transitions"]["total"]
        self.assertEqual(totals["exact-unknown"], 1)
        self.assertEqual(totals["exact-exact"], 46)
        del answers[key]
        with self.assertRaisesRegex(ValueError, "missing observations"):
            study.compare(packet, answers)
