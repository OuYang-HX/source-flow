from unittest import TestCase

from evaluation.quality import paint_helper_study as study


class PairedHelpers(TestCase):
    def test_default_contract_and_opt_in(self):
        first = study.observations(study.ROOT.with_name("paint_helper_initial"))
        final = study.observations()
        self.assertEqual(first["direct"], final["direct"])
        self.assertEqual(first["locals"]["total"]["unknown"], 2)
        self.assertEqual(final["scan"]["totals"]["unlabelled"], 28)
        self.assertEqual(final["paired"], dict(gained=70, lost=0, deferred=28, added=0))
        for split in ("calibration", "heldout"):
            base, opt = (final[name]["splits"][split] for name in study.OPTIONS)
            self.assertEqual((base["unknown"], base["selected"], base["fp"]), (35, 56, 14))
            self.assertEqual((opt["exact"], opt["selected"], opt["tp"], opt["tn"]), (35, 42, 21, 14))
            for counts in (base, opt):
                self.assertEqual((counts["reachOnlySelected"], counts["guards"]), (7, 21))
                self.assertFalse(sum(counts[k] for k in ("missing", "wrong", "fn", "guardFailures")))
        for lang, groups in first["locals"]["cells"].items():
            if lang != "go":
                self.assertEqual(groups, final["locals"]["cells"][lang])
