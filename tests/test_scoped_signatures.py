from unittest import TestCase

from evaluation.quality import scoped_signatures as scoped


class RepeatedDeclarations(TestCase):
    def test_both_platforms_have_identical_nontiming_outputs(self):
        for filename in ("checks.json","reuse.json"):
            def semantic(prefix):
                stamp = scoped.read(scoped.ROOT/(prefix+filename))
                times = stamp.get("timing",stamp).pop("timesNs")
                self.assertTrue(times and all(type(v) is int and v > 0 for v in times.values()))
                return stamp
            self.assertEqual(semantic(""),semantic("windows-"))

    def test_shared_declaration_tables_do_not_change_results(self):
        for filename in ("checks.json","reuse.json"):
            def semantic(prefix):
                stamp = scoped.read(scoped.ROOT/(prefix+filename))
                stamp.pop("engine")
                stamp.get("timing",stamp).pop("timesNs")
                return stamp
            self.assertEqual(semantic(""),semantic("shared-"))

    def test_evidence_and_report_equality(self):
        self.assertEqual(scoped.read(scoped.ROOT/"checks.json")["raw"],
                         "e2e475fc907446797348c195a242f96867f7effc21f90c5abaf33c23a7d2a503")
        replay = scoped.observations()
        self.assertEqual(replay["changes"]["withSupport"],
                         {"newlyDeferred":182,"unknown-unknown":1895,"unknown-void":1575,"void-void":1835})
        self.assertEqual(replay["changes"]["alone"], {"unknown-unknown":5305})
        self.assertEqual(replay["changes"]["exercise"], {"value-value":23,"void-void":20,"unknown-unknown":10})
        self.assertEqual(replay["withSupport"]["total"]["kept"],523)
        subset = replay["withSupport"]["subset"]
        self.assertEqual((subset["void"],subset["unknown"],subset["review_tp"],subset["review_fp"]),
                         (128,213,17,30))
        self.assertEqual(replay["timing"]["reports"],395)
        self.assertEqual(replay["timing"]["sha256"],
                         "ae41125f1c3abbd2b71969fc61be678f92131650596b27aa3e622a3986ec339d")
