"""Replay the exact pages while keeping just one copy of each graph."""
from unittest import TestCase

from evaluation.quality import context_queue


class ContextQueue(TestCase):
    def test_selection(self):
        data = context_queue.observations()
        total = data["total"]
        self.assertEqual((total["inputs"], total["kept"], total["guards"]), (336, 224, 112))
        self.assertEqual((total["kept_route"], total["kept_unknown"]), (112, 112))
        self.assertEqual((total["fp"], total["fn"], total["guardFailures"]), (0, 0, 0))
        for counts in data["splits"].values():
            self.assertEqual((counts["tp"], counts["tn"], counts["guards"]), (56, 56, 56))
        self.assertLess(total["nonemptyBytes"], total["queueBytes"])
        self.assertLess(total["queueBytes"], total["plainBytes"])
