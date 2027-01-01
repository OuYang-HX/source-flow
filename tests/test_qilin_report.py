"""Check the published evaluation without a network, compiler or upstream sources."""
from unittest import TestCase
from evaluation.quality import qilin_report as report


class QilinReport(TestCase):
    def test_frozen_denominators_separate_unknowns_and_losses(self):
        result = report.verify()
        samples = result["results"]
        for name, size in (("heldout",57),("calibration",91),("all",148)):
            for mode in ("combined","observed"):
                self.assertEqual(sum(samples[name][mode].values()), size)
        self.assertEqual(samples["all"]["combined"],
                         dict(agree=18,aliasAsDistinct=1,distinctAsAlias=1,unknown=128))
        self.assertEqual(samples["all"]["observed"],
                         dict(agree=61,aliasAsDistinct=1,distinctAsAlias=0,unknown=86))
        self.assertEqual(samples["all"]["changes"],dict(gained=47,lost=4,introduced=1))
        self.assertEqual(samples["heldout"]["observed"],
                         dict(agree=34,aliasAsDistinct=0,distinctAsAlias=0,unknown=23))
        self.assertEqual(result["decisions"],dict(solved=62,unsupported=84,exhausted=2))

    def test_independent_drawing_observations(self):
        saved = report.trial.read(report.trial.ROOT/"linux.json")
        self.assertEqual(report.trial.lessons(),saved["lessons"])
        self.assertEqual(report.verify()["lessons"],
                         {"must-must":6,"distinct-distinct":6,"may-may":4,"unknown-unknown":4})
