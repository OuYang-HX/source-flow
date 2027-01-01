from unittest import TestCase

from evaluation.quality import sketch_anchor_study as study
from evaluation.quality.scaling import read


class AnchorLessons(TestCase):
    def test_every_side_is_preserved_and_suggested_links_are_pending(self):
        results = study.score(read(study.ROOT/"checks.json"))
        self.assertEqual((study.ROOT/"positions.yml").read_bytes(),study.positions.render(study.RULES))
        self.assertEqual(results["scan"]["candidates"],1034)
        for split,count in (("calibration",77),("heldout",121)):
            prior = results["prior"][split]
            after = results["anchor"][split]
            self.assertEqual((prior["correct"],prior["missing"]),(0,count))
            self.assertEqual((after["correct"],after["missing"],after["wrong"]),(count,0,0))
            self.assertEqual((after["protections"],after["guardFailures"]),(44,0))
            self.assertEqual((after["badStatus"],after["deferred"]),(0,0))
            self.assertEqual(after["items"]+count,prior["items"])
