from unittest import TestCase
from evaluation.quality import branch_inventory_study as study


class BranchRecords(TestCase):
    def test_full_selection(self):
        results = study.observations()
        totals = results["scan"]["totals"]
        self.assertEqual((totals["reached"], totals["unlabelled"]), (840, 2680))
        for name in study.MODELS:
            item = results[name]
            self.assertEqual(item["previous"]["selected"],120)
            for part in item["splits"].values():
                self.assertEqual((part["regular"],part["exact"],part["guards"]), (40,40,20))
                self.assertEqual((part["tp"],part["tn"],part["fp"],part["fn"]), (20,20,0,0))
                self.assertEqual((part["guardFailures"],part["missing"],part["selected"]), (0,0,40))
