"""Check the immutable input inventory without invoking the analyzer."""
from collections import Counter
from unittest import TestCase

from evaluation.quality import split_handles_study as study


class InputInventory(TestCase):
    def test_whole_call_positions_and_totals(self):
        cards = study.tasks()
        self.assertEqual(len(cards), 480)
        self.assertEqual(Counter(c["expected"] for c in cards.values()),
                         {"present":160, "absent":160, "unknown":160})
        for c in cards.values():
            self.assertEqual(c["options"]["branches"], "zero-tests")
            target = c["source"].encode()[c["start"]:c["end"]]
            self.assertTrue(target.startswith(b"color(") and target.endswith(b")"))
