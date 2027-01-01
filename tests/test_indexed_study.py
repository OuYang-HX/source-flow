"""Verify against saved alias evidence, without the upstream sources."""
from unittest import TestCase

from evaluation.quality import indexed_study


class IndexedStudy(TestCase):
    def test_labeled_relations_and_legacy_replay(self):
        rows = indexed_study.observations()
        self.assertEqual(rows["public"], dict(inputs=74, gained=5, lost=0, conflicts=0, wrong=0, unknown=22))
        self.assertEqual(rows["matrices"]["prior"], {
            "alias/alias": 17, "distinct/distinct": 30, "alias/unknown": 9, "distinct/unknown": 18})
        self.assertEqual(rows["matrices"]["indexed"], {
            "alias/alias": 13, "distinct/distinct": 30, "alias/unknown": 13, "distinct/unknown": 18})
        self.assertEqual(rows["matrices"]["combined"], {
            "alias/alias": 20, "distinct/distinct": 32, "alias/unknown": 6, "distinct/unknown": 16})
        self.assertEqual(sum(rows["inapplicable"].values()), 46)
        self.assertEqual(rows["lessons"]["default"]["total"], {"unknown": 48, "protected": 16})
        after = rows["lessons"]["indexed"]
        for split in ("calibration", "heldout"):
            self.assertEqual(after[split], {"exact": 24, "protected": 8})
        for family in ("array", "array-list", "linked-list", "map"):
            self.assertEqual(after[family], {"exact": 12, "protected": 4})
