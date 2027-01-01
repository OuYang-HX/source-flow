from unittest import TestCase

from evaluation.quality import result_shapes_study as results, windows_study as windows


class ProfileReplays(TestCase):
    def test_window_certificates(self):
        self.assertEqual(windows.read(windows.ROOT/"checks.json")["raw"],
                         "1f17cf69e38890cc85c1bbaee89a29648ec06cf551cd3cd06b96e0fb23cdfddb")
        scores = windows.observations()
        self.assertEqual(len(scores["cells"]), 10)
        total = scores["total"]
        self.assertEqual(sum(scores["splits"].values(), windows.Counter()), total)
        self.assertEqual(sum(scores["cells"].values(), windows.Counter()), total)
        self.assertEqual((total["exact"],total["guards"],total["certificates"]), (858,140,1843))
        self.assertFalse(total["guardFailures"] or total["missing"] or total["wrong"])
        self.assertEqual((total["marginal_fp"],total["joint_fp"],total["review_fp"]), (18,0,313))
        self.assertEqual((total["joint_tp"],total["review_tp"]), (447,447))

    def test_java_statement_evidence(self):
        self.assertEqual(results.read(results.ROOT/"checks.json")["raw"],
                         "11d8404c5e0cb154f6e45434ab4e936b148a459ab44ad334dffac07cfce2d180")
        scores = results.observations()
        self.assertEqual(scores["total"]["calls"], 5305)
        self.assertEqual(scores["total"]["unknownResult"], 5305)
        self.assertEqual(scores["total"]["missing"], 0)
        group = scores["overall"]
        self.assertEqual((group["review_tp"],group["review_fp"],group["undecided"]), (17,30,47))
