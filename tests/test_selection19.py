"""Control drift, guard accounting and public-to-direct equivalence."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import selected, selected_evidence as se


class SelectedControls(unittest.TestCase):
    def test_protocols_and_nonoverlapping_denominators(self):
        locked = selected.manifest()
        self.assertEqual(len(locked["protocols"]), 12)
        self.assertEqual(sum(x["sites"] for x in locked["primary"].values()), 2119)
        self.assertEqual(sum(x["sites"] for x in locked["external"].values()), 384)
        self.assertEqual(locked["primary"]["sql_projection_oracle"]["paired"], 35)

    def test_contracts_reproduce_and_duplicate_targets_do_not_count(self):
        import json
        with TemporaryDirectory() as t:
            target = Path(t)
            panels = selected._contracts(target)
            self.assertEqual(panels["positional_origins"]["known"], dict(plain=172, contract=172))
            self.assertEqual(panels["event_order"]["outcomes"], dict(correct=738))
            self.assertEqual(panels["copy_members"]["outcomes"], dict(correct=362))
            self.assertEqual(panels["text_comparison"]["outcomes"], dict(matched=99, protected=29))

            def read(key):
                return json.loads((target / (key+".json")).read_bytes())
            stats = se._Counts()
            stats.calls(read("positional_origins"))
            stats.before(read("event_order"), read("event_order-score"))
            stats.comparisons(read("text_comparison"))
            self.assertEqual(len(stats.seen), 450)
            self.assertEqual(stats.excluded["order/self"], 297)
            self.assertEqual(len(stats.counts), 14)
            self.assertEqual(Counter(k for k, _ in stats.counts), {683: 2, 696: 9, 187: 3})
            for counts in stats.counts.values():
                self.assertTrue(counts["correctPositive"] and counts["correctNegative"])
                self.assertEqual(counts["negativeRetained"], counts["negative"])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                stats.comparisons(read("text_comparison"))

    def test_expanded_effect_controls_preserve_disagreements(self):
        with TemporaryDirectory() as t:
            panels = selected._classroom(Path(t))
        self.assertEqual(panels["binding_paths"]["outcomes"], {"matched": 61, "protected": 20})
        self.assertEqual(panels["ecma_writes"]["outcomes"], {"matched": 316, "protected": 20})
        self.assertEqual(panels["sql_projection_oracle"]["outcomes"], {"matched": 47, "protected": 18})
        self.assertEqual(panels["sql_projection_oracle-paired"]["outcomes"], {"matched": 29, "protected": 6})
        result = panels["ecma_effects_oracle"]
        self.assertEqual(sum(result["outcomes"].values()), 306)
        self.assertEqual(result["evidence"]["exact"], 271)
        self.assertEqual(sum(result["exact"].values()), 271)
