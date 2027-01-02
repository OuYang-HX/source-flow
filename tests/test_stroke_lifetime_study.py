"""Keep the first run visible without adding it to the coverage matrix."""
from unittest import TestCase

from evaluation.quality import layers, stroke_lifetime_study as study


class StrokeLifetimeArchive(TestCase):
    def test_original_run_is_not_promoted(self):
        result = study.observations()
        counts = result["lifetime"]["total"]
        self.assertEqual((counts["exact"],counts["guards"]),(160,40))
        self.assertGreater(counts["guardFailures"],0)
        self.assertNotIn("stroke_lifetime",layers.LAYERS)
        scan = result["scan"]["totals"]
        self.assertEqual(scan["keptOutside"],scan["unlabelled"])
