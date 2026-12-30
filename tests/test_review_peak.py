"""Publication of repeated control selections across mapped revisions."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from tests.test_review_ownership import containers, positions


class ControlPublication(TestCase):
    def test_duplicate_branch_and_distinct_points_across_revisions(self):
        file = "paint.py"
        source = b"def paint(n):\n    if n:\n        total = n + 1\n        return total\n    return n\n"
        files = {file: source}
        first, second = positions(file, source)
        rows = [first, second, dict(first, ruleId="extra")]
        report = review(files, files, rows, before_records=rows, captures="X", facts="control")
        self.assertEqual(len(report["items"]), len(rows))
        seen = set()
        for row, item in zip(rows, report["items"], strict=True):
            reference = review(None, files, [row], captures="X", facts="control")
            expected = reference["items"][0]["after"]["facts"]["control"]
            self.assertTrue(expected["branches"])
            for side in ("before", "after"):
                graph = item[side]["facts"]["control"]
                self.assertEqual(graph, expected)
                ids = set(containers(graph))
                self.assertTrue(ids.isdisjoint(seen))
                seen.update(ids)
        snapshot = deepcopy(report["items"][1:])
        graph = report["items"][0]["before"]["facts"]["control"]
        graph["blocks"][0]["byteOffset"].clear()
        graph["edges"][0].clear()
        graph["branches"][0].clear()
        self.assertEqual(report["items"][1:], snapshot)
