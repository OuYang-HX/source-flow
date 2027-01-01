from unittest import TestCase

from evaluation.quality import row_lineage as study


class RowSetTransitions(TestCase):
    def test_report_both_interpretations_without_substitution(self):
        result = study.observations()
        self.assertEqual((result["changedColumns"], result["markerSets"]), (0, 2))
        for question, expected in (("columns", [71, 4, 30, 127, 4, 6]),
                                   ("withMarkers", [72, 3, 30, 128, 5, 5])):
            groups = result[question]["after"]
            self.assertEqual([groups["total"][k] for k in ("exact", "wrong", "unknown", "tp", "fp", "fn")], expected)
            self.assertEqual(groups["heldout"], result["columns"]["after"]["heldout"])
            self.assertEqual(groups["total"]["unresolved"], 52)
