"""Integrity of the fixed event workload and answers."""
from copy import deepcopy
from unittest import TestCase

from evaluation.quality import hue_cost as cost


class HueCost(TestCase):
    def test_registered_work(self):
        batch = cost._jobs()
        self.assertEqual([j["id"] for j in batch],
                         ["single/1", "six/6", "distinct/192", "repeated/192", "overflow/192", "mixed/192"])
        for panel, expected in zip(batch, (1, 6, 192, 6, 48, 8), strict=True):
            self.assertEqual(len({cost._digest(r["query"]) for r in panel["rows"]}), expected)
            self.assertEqual(len({id(r["query"]["contract"]) for r in panel["rows"]}), len(panel["rows"]))
            self.assertEqual(len(cost._trial(panel, "ns")["answers"]), 64)
        self.assertEqual(batch, cost._jobs())

    def test_mixed_and_invalid_cannot_trade_off(self):
        row = deepcopy(cost._jobs()[-1])
        self.assertEqual([sum(r["reason"] == status for r in row["rows"])
                          for status in ("solved", "invalid_input", "indeterminate")], [144, 24, 24])
        row["rows"] = row["rows"][:8]
        self.assertEqual(cost._trial(row, "peakBytes")["answers"], cost._trial(row, "ns")["answers"])
        row["rows"][-1]["reason"] = "solved"
        with self.assertRaisesRegex(ValueError, "wrong decision"):
            cost._trial(row, "ns")
        row["rows"] = row["rows"][:6]
        row["rows"][4]["status"] = "mixed"
        with self.assertRaisesRegex(ValueError, "wrong event status"):
            cost._trial(row, "ns")
