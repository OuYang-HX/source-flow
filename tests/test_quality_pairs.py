from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import pairs


class ReadChanges(TestCase):
    def paired(self, a, b):
        with patch.object(pairs, "_verified_read", side_effect=[(a, {}), (b, {})]):
            return pairs.compare(".", ".")

    def test_directional_changes_not_net_counts(self):
        a = {("a.py", 1): ("E0601", "hit"), ("a.py", 2): ("E0601", "unknown"),
             ("b.py", 2): ("silent", "unknown")}
        b = {("a.py", 2): ("E0601", "hit"), ("a.py", 1): ("E0601", "unknown"),
             ("b.py", 2): ("silent", "extra")}
        result = self.paired(a, b)
        self.assertEqual(result["pairs"], 3)
        self.assertEqual(len(result["changes"]), 3)
        self.assertEqual(result["transitions"]["E0601"], {"hit -> unknown": 1, "unknown -> hit": 1})
        self.assertEqual(result["transitions"]["silent"], {"unknown -> extra": 1})

    def test_no_comparison_if_inputs_differ(self):
        a = {("a.py", 1): ("E0601", "hit")}
        for b in ({}, {("a.py", 2): ("E0601", "hit")}, {("a.py", 1): ("silent", "extra")}):
            with self.assertRaises(ValueError):
                self.paired(a, b)
