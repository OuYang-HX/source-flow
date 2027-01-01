"""The saved-text preimage is independently captured with the same contract."""
from unittest import TestCase

from evaluation.quality.origin_pair import read
from evaluation.quality.snapshot_text_study import TRIAL


class SnapshotTextStudy(TestCase):
    def test_frozen_before_and_after(self):
        stats = TRIAL.observations()
        metadata = read(TRIAL.root / "checks.json")
        self.assertEqual(metadata["priorRaw"], "447864446bf6930e65aa7993ae515a64b535c3ba8a6cf2d1b70bd72704ba16e4")
        self.assertEqual(metadata["prior"], "abc7a631a3478eea961841f5a07db89acd0505032cd65516406d10b8d367397f")
        self.assertEqual(TRIAL.modes["old"], TRIAL.modes["new"])
        self.assertEqual(stats["scan"]["totals"], dict(candidates=485, unlabelled=365, inputs=120, reached=120))
        self.assertEqual((stats["total"]["old_sent"], stats["total"]["new_sent"]), (105986, 83670))
        self.assertEqual(len(stats["cells"]), 6)
        for groups in stats["cells"].values():
            self.assertEqual(set(groups), {"calibration", "holdout"})
            for split, row in groups.items():
                self.assertEqual(row["old_exact"], 5 if split == "calibration" else 2)
                self.assertEqual((row["new_exact"], row["guards"], row["old_kept"], row["new_kept"]), (7,3,8,6))
                self.assertEqual((row["new_tp"], row["new_tn"]), (3,4))
                for key in ("old_wrong", "new_unknown", "new_wrong", "old_guardFailures", "new_guardFailures",
                            "missing", "lostAnswers", "lostRequired", "old_fn", "new_fn", "new_fp"):
                    self.assertEqual(row[key], 0)
