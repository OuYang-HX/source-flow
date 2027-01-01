from collections import Counter
from unittest import TestCase

from evaluation.quality import layers, native_stage_study as study


class NativeStageEvidence(TestCase):
    def test_retains_both_regular_and_protected_abstentions(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (144, 144, 36))
        for split in ("calibration", "heldout"):
            total = sum((result[m]["splits"][split] for m in study.MODELS), Counter())
            self.assertEqual((total["inputs"], total["exact"], total["unknown"], total["guards"]), (72, 44, 4, 24))
            self.assertEqual((total["structuralSelected"], total["selected"], total["fp"]), (61, 50, 2))
            self.assertFalse(sum(total[k] for k in ("missing", "wrong", "structuralWrong", "fn", "guardFailures")))

    def test_distinct_models_share_one_cell(self):
        native = {k: [r for r in v if r["report"] == "native_stage.md"] for k, v in layers.entries().items()}
        self.assertEqual({k for k, v in native.items() if v}, {(n, l) for n in (205, 206) for l in ("c", "cpp", "rust")})
        for rows in native.values():
            if rows:
                self.assertEqual({r["contract"]["storage"] for r in rows}, {"indexed", "fields"})
