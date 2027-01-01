from unittest import TestCase

from evaluation.quality import joint_study as study, layers


class Coordinates(TestCase):
    def test_joint_expressions_and_tuples(self):
        result = study.observations()
        self.assertEqual(result["scan"]["totals"]["unlabelled"], 330)
        for model in study.MODELS:
            self.assertEqual(result["independentWouldRetain"][model], 40)
            for split in result[model]["splits"].values():
                self.assertEqual((split["tp"], split["tn"], split["guards"], split["exact"]), (20, 20, 20, 40))
                self.assertEqual(split["selected"], 40)
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "guardFailures", "fp", "fn")))

    def test_only_registered_arithmetic_questions(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "joint.md" for r in entries)},
                         {(n, lang) for n in (118, 805, 131) for lang in study.helper_local_cases._EXTENSIONS})
