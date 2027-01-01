"""Replay both versions of the same Go accumulator question independently."""
from unittest import TestCase

from evaluation.quality.go_caption_study import TRIAL
from evaluation.quality.scaling import read


class GoCaptionStudy(TestCase):
    def test_zero_value_storage(self):
        stats = TRIAL.observations()
        meta = read(TRIAL.root/"checks.json")
        self.assertEqual(meta["priorRaw"], "fba64d49114148dd9a7a233f7749b4816cccd025c41a948f14de2a602206d132")
        self.assertEqual(meta["prior"], "8f6a56ca23e170ebc685d07ac82a6a1945d88b444c87413c913adb05021059bb")
        self.assertEqual(TRIAL.modes["old"], TRIAL.modes["new"])
        self.assertEqual(stats["scan"]["totals"], dict(inputs=24, candidates=81, reached=24, unlabelled=57))
        self.assertEqual((stats["total"]["old_sent"], stats["total"]["new_sent"]), (25656, 18524))
        self.assertEqual(set(stats["cells"]), {"go"})
        for split in ("calibration", "holdout"):
            row = stats["cells"]["go"][split]
            self.assertEqual((row["old_unknown"], row["new_exact"], row["guards"]), (8, 8, 4))
            self.assertEqual((row["old_kept"], row["new_kept"], row["new_tp"], row["new_tn"]), (12, 8, 4, 4))
            for key in ("missing", "lostAnswers", "lostRequired", "old_guardFailures", "new_guardFailures",
                        "new_fp", "new_fn", "new_unknown", "new_wrong"):
                self.assertEqual(row[key], 0)
