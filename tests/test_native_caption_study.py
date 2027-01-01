"""Old unsupported results and current immutable native answers on the same sites."""
from unittest import TestCase

from evaluation.quality.native_caption_study import TRIAL
from evaluation.quality.scaling import read


class NativeCaptionStudy(TestCase):
    def test_language_splits(self):
        stats = TRIAL.observations()
        info = read(TRIAL.root / "checks.json")
        self.assertEqual(info["priorRaw"], "5352c59cd2a970b13eabb5a181441454ee5f56c5602ca5100465e78ce1998c34")
        self.assertEqual(info["prior"], "83b0d9ed7eed982425703f2c0aac916a815fb19729e16f2b060270e7c40c2b71")
        self.assertEqual(TRIAL.modes["old"], TRIAL.modes["new"])
        self.assertEqual(stats["scan"]["totals"], dict(candidates=183, unlabelled=111, inputs=72, reached=72))
        self.assertEqual((stats["total"]["old_sent"], stats["total"]["new_sent"]), (74158, 51409))
        self.assertEqual(set(stats["cells"]), {"rust", "c", "cpp"})
        for groups in stats["cells"].values():
            for split in ("calibration", "holdout"):
                row = groups[split]
                self.assertEqual((row["old_unknown"], row["new_exact"], row["guards"]), (8, 8, 4))
                self.assertEqual((row["old_kept"], row["new_kept"], row["new_tp"], row["new_tn"]), (12, 8, 4, 4))
                for key in ("old_wrong", "new_unknown", "new_wrong", "old_guardFailures", "new_guardFailures",
                            "missing", "lostAnswers", "lostRequired", "old_fn", "new_fn", "new_fp"):
                    self.assertEqual(row[key], 0)
