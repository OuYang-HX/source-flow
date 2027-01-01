from unittest import TestCase

from evaluation.quality import fowler_words, layers, word_policies_study as study


class AcceptanceCorpus(TestCase):
    def test_fowler_full_string_denominator(self):
        groups=fowler_words.observations()
        t=groups["total"]
        self.assertEqual((t["total"],t["partial"],t["options"],t["eligible"]),(345,95,7,243))
        self.assertEqual((t["tp"],t["tn"],t["unknown_yes"],t["unknown_no"]),(148,7,78,10))
        self.assertEqual((groups["heldout"]["eligible"], t["fp"],t["fn"]),(61,0,0))

    def test_archived_acceptance_rows(self):
        result = study.observations()
        self.assertEqual(dict(result["scan"]["totals"]),dict(inputs=660,reached=660,candidates=760,unlabelled=100))
        for model in study.MODELS:
            self.assertEqual(len(result[model]["cells"]),11)
            for lang in result[model]["cells"].values():
                for row in lang.values():
                    self.assertEqual((row["tp"],row["tn"],row["exact"],row["guards"],row["selected"]),
                                     (3,2,5,1,4))
                    self.assertFalse(sum(row[k] for k in ("wrong","missing","guardFailures","unknown","fn","fp")))
        self.assertEqual(sum(any(r["report"]=="word_policies.md" for r in values)
                             for values in layers.entries().values()),55)
