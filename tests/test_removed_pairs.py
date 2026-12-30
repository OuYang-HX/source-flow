"""Compare deletion-only pairing with the independent reference."""
import unittest
from unittest.mock import patch

from jstring.review import _pair, _Site, review
from tests.test_pair_scope_cost import reference
from tests.test_review_pending import BASE, selections


class RemovedPairs(unittest.TestCase):
    def test_removed_order_and_ambiguous_anchors(self):
        def site(i, lang="python"):
            p = i, i+1
            return _Site("lesson.py", "function", "UNIT", p, p, names=("draw",), language=lang)

        old = [site(i) for i in range(13)]
        for n in range(len(old)+1):
            new = [site(i, None if i % 2 else "python") for i in reversed(range(n))]
            projected = list(reversed(old[:n]))
            for previous in (old, old+[site(3)], list(reversed(old)), old[:]):
                args = previous, new, projected
                self.assertEqual(list(_pair(*args)), list(reference(*args)))
        with self.assertRaises(ValueError):
            list(_pair(old, [], [None]))

    def test_removed_results_and_stats(self):
        for head, matches in [(BASE, selections()[:1]), (BASE, []), ({}, [])]:
            for pending in (False, True):
                opts = dict(captures="X", before_records=selections(), facts="state", pending_only=pending)
                before, after = {}, {}
                with patch("jstring.review._pair", side_effect=reference):
                    expected = review(BASE, head, matches, stats=before, **opts)
                result = review(BASE, head, matches, stats=after, **opts)
                self.assertEqual((result, after), (expected, before))
                self.assertEqual(sum(r["status"] == "removed" for r in result["items"]), 2-len(matches))
