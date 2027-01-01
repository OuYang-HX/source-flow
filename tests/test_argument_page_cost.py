from unittest import TestCase

from evaluation.quality.argument_page_cost import measure


class ArgumentPageCost(TestCase):
    def test_same_additions_in_separate_and_merged_reports(self):
        result = measure(count=8, sizes=(1, 8), rounds=1)
        single, merged = result["groups"]
        self.assertEqual((single["reports"], merged["reports"]), (8, 1))
        for group in (single, merged):
            self.assertEqual((group["kept"], group["deferred"], group["correct"]), (4, 4, 8))
            self.assertEqual(group["falseKeeps"] + group["falseDeferrals"], [])
            for name, n in (("ordinary", 8), ("queue", 4)):
                view = group[name]
                self.assertEqual(view["items"], n)
                self.assertEqual(view["recordsSha256"], single[name]["recordsSha256"])
                self.assertLessEqual(view["totalBytes"], view["pages"] * 4096)
                self.assertGreater(view["sentBytes"], 0)
                self.assertEqual(view["sentBytes"] == view["totalBytes"], view["emptyPages"] == 0)
            for name in ("analysis", "ordinary", "queue"):
                self.assertEqual(group["samplesNs"][name], [group["medianNs"][name]])
        self.assertEqual(single["queue"]["emptyPages"], 4)
        self.assertEqual(single["queue"]["pages"], 8)
        self.assertEqual(merged["queue"]["emptyPages"], 0)
        self.assertGreater(merged["ordinary"]["pages"], 1)
