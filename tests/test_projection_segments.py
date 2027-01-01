from unittest import TestCase

from evaluation.quality import projection_segments as study


class SegmentComparison(TestCase):
    def test_both_public_interpretations_and_ordered_outputs(self):
        result = study.observations()
        for name, expected in (("columns", [88, 6, 11, 162, 6, 6]),
                               ("withMarkers", [89, 5, 11, 163, 7, 5])):
            row = result[name]
            self.assertEqual(row["previouslySolvedChanged"], 0)
            counts = row["after"]["total"]
            self.assertEqual([counts[k] for k in ("exact","wrong","unknown","tp","fp","fn")], expected)
            self.assertEqual(counts["unresolved"], 17)
            self.assertEqual(row["transitions"]["heldout"]["unknown-exact"], 3)
        for partition in result["classroom"].values():
            self.assertEqual(dict(partition), dict(inputs=19, guards=6, guardFailures=0, exact=13))
