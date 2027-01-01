from unittest import TestCase

from evaluation.quality import signatures_study as study


class SnapshotDeclarations(TestCase):
    def test_declarations_and_real_queue(self):
        stamp = study.read(study.ROOT/"checks.json")
        self.assertEqual(stamp["raw"], "1416c9a133f6d0b816d081f5e2c7fd6ff75a3de1e2982379c5a138a4623a4ec6")
        obs = study.observations()
        self.assertEqual(obs["exercise"]["calibration"]["exact"], 25)
        self.assertEqual(obs["exercise"]["held"]["exact"], 28)
        self.assertEqual(obs["exercise"]["held"]["unknown"], 10)
        self.assertEqual(obs["alone"]["total"]["unknown"], 5305)
        total = obs["withSupport"]["total"]
        self.assertEqual((total["void"], total["unknown"], total["kept"]), (1835, 3470, 705))
        for key in ("alone", "withSupport"):
            part = obs[key]["subset"]
            self.assertEqual((part["review_tp"], part["review_fp"], part["unresolved"]), (17, 30, 47))
            self.assertEqual(sum(obs[key]["splits"].values(), study.Counter()), part)

    def test_unknown_empty_or_conflicting_proof_cannot_be_deferred(self):
        for events in ([], [dict(kind="unknown", support=[])], [dict(kind="void", support=[])],
                       [dict(kind="value", support=[[0,1,5]])]):
            with self.assertRaises(ValueError):
                study.record(dict(events=events, kept=False))
