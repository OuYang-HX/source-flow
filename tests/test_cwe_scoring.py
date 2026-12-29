"""Fixed examples for method-level scoring and candidate workload."""
import unittest
from dataclasses import replace

from evaluation.cwe.scoring import Sample, score


ROWS = (
    Sample("a", 369, "alpha", "10", True, 3, 1),
    Sample("b", 369, "beta", "01", True, 2, 0),
    Sample("c", 190, "alpha", "10", True, 0, 0),
    Sample("d", 369, "alpha", "01", False, 2, 0),
    Sample("e", 369, "beta", "01", False, 1, 0),
    Sample("f", 190, "alpha", "10", False, 3, 1),
    Sample("g", 190, "alpha", "1", False, 0, 0),
)


class ScoringTests(unittest.TestCase):
    def test_workload_and_method_predictions(self):
        total = score(ROWS)["overall"]
        self.assertEqual((total["methods"], total["positives"], total["negatives"]), (7, 3, 4))
        self.assertEqual(total["baseline"], {
            "sites": 11, "reviews": 5, "tp": 2, "fp": 3, "tn": 1, "fn": 1,
            "precision": 2/5, "recall": 2/3, "f1": 1/2, "fpr": 3/4,
        })
        self.assertEqual(total["combined"], {
            "sites": 2, "reviews": 2, "tp": 1, "fp": 1, "tn": 3, "fn": 2,
            "precision": 1/2, "recall": 1/3, "f1": 2/5, "fpr": 1/4,
        })
        delta = total["delta"]
        self.assertAlmostEqual(delta["precisionGain"], 0.1)
        self.assertEqual(delta["recallGain"], -1/3)
        self.assertEqual(delta["lostPositives"], 1)
        self.assertEqual((delta["sitesRemoved"], delta["siteReduction"]), (9, 9/11))
        self.assertEqual((delta["reviewsRemoved"], delta["reviewReduction"]), (3, 3/5))
        self.assertEqual((delta["falsePositivesRemoved"], delta["falsePositiveReduction"]), (2, 2/3))

    def test_sorted_partitions(self):
        report = score(iter(ROWS))
        self.assertEqual(report, score(reversed(ROWS)))
        self.assertEqual(list(report["byCwe"]), ["190", "369"])
        self.assertEqual(list(report["byFamily"]), ["190/alpha", "369/alpha", "369/beta"])
        self.assertEqual(list(report["byVariant"]), ["01", "10"])
        for name in ("byCwe", "byFamily", "byVariant"):
            groups = report[name].values()
            self.assertEqual(sum(group["methods"] for group in groups), 7)
            for stage in ("baseline", "combined"):
                for field in ("sites", "reviews", "tp", "fp", "tn", "fn"):
                    self.assertEqual(sum(g[stage][field] for g in groups),
                                     report["overall"][stage][field])

    def test_no_hits_and_one_class(self):
        missed = score([ROWS[2]])["overall"]
        self.assertIsNone(missed["baseline"]["precision"])
        self.assertIsNone(missed["baseline"]["fpr"])
        self.assertEqual(missed["baseline"]["recall"], 0)
        self.assertEqual(missed["baseline"]["f1"], 0)
        for field in ("siteReduction", "reviewReduction", "falsePositiveReduction", "precisionGain"):
            self.assertIsNone(missed["delta"][field])
        negative = score([ROWS[3]])["overall"]
        self.assertEqual(negative["baseline"]["precision"], 0)
        self.assertIsNone(negative["combined"]["f1"])
        self.assertIsNone(negative["combined"]["recall"])
        self.assertIsNone(negative["delta"]["precisionGain"])
        self.assertIsNone(negative["delta"]["recallGain"])
        self.assertEqual(negative["delta"]["falsePositiveReduction"], 1)

    def test_invalid_samples(self):
        for changes in ({"raw": -1}, {"kept": -1}, {"kept": 4}, {"raw": True},
                        {"kept": False}, {"label": 1}, {"raw": 3.0}, {"key": ""}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                score([replace(ROWS[0], **changes)])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            score([ROWS[0], replace(ROWS[2], key="a")])
