"""Score the fixed position contracts and verify the sparse catalog extension."""
from unittest import TestCase

from evaluation.quality import layers, linear_study as study


class AffineCoordinates(TestCase):
    def test_replay(self):
        answers = study.observations()
        for topic, yes in (("allowed", 80), ("oneStep", 40)):
            total = answers[topic]["total"]
            self.assertEqual((total["inputs"], total["regular"], total["exact"]), (200, 160, 160))
            self.assertEqual((total["tp"], total["tn"]), (yes, 160 - yes))
            self.assertEqual((total["fp"], total["fn"], total["wrong"], total["missing"]), (0, 0, 0, 0))
            self.assertEqual((total["guards"], total["guardFailures"]), (40, 0))
            for split in answers[topic]["splits"].values():
                self.assertEqual((split["tp"], split["exact"]), (yes // 2, 80))
        self.assertLess(answers["allowed"]["total"]["queueBytes"], answers["allowed"]["total"]["plainBytes"])
        supplements = [(key, row) for key, values in layers.entries().items() for row in values
                       if row["report"] == "linear.md"]
        self.assertEqual(len(supplements), 20)
        self.assertEqual({key for key, row in supplements if row["previous"] == "open"}, {(687, "c"), (687, "cpp")})
        self.assertFalse(any(key[1] == "sql" for key, _ in supplements))
