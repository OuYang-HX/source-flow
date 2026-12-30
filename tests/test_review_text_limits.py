"""Budgets for the positional PR table are independent of successful local reads."""
import json
import unittest
from unittest.mock import patch

from jstring.review_context import context_json
from jstring.review_text import Alignment
from tests.test_review_text_delta import compare, drawing


class TableLimits(unittest.TestCase):
    def test_no_partial_comparison_and_no_persisted_tokens(self):
        before, after = drawing("'north'"), drawing("'south'")
        for name, limit in [("_MAX_CHARS", 8), ("_MAX_READS", 1), ("_MAX_GROUPS", 1), ("_MAX_DISTINCT", 1)]:
            with self.subTest(name=name), patch("jstring.review_text." + name, limit):
                report = compare(before, after)
                item, = report["items"]
                for side in ("before", "after"):
                    self.assertTrue(item[side]["facts"]["argument_sources"]["complete"])
                result = item["textDelta"]
                self.assertEqual(result["status"], "exhausted")
                self.assertFalse(result["complete"])
                self.assertNotIn("same", result)
                self.assertEqual(json.loads(context_json(report))["items"][0]["textDelta"],
                                 {"comparison": "unknown"})
                self.assertTrue(item["needsReview"])
        item, = compare(before, after)["items"]
        self.assertEqual(item["textDelta"]["changed"], [0, 1])

    def test_one_interned_value_covers_repeated_reads(self):
        with patch("jstring.review_text._MAX_DISTINCT", 1):
            report = compare(drawing("'gray'"), drawing("'gr' + 'ay'"), rules=("fill", "edge"))
            self.assertEqual([row["textDelta"]["same"] for row in report["items"]], [[0, 1]] * 2)

    def test_faults_escape_and_observer_releases_text(self):
        events = []
        record = Alignment.record

        def fail(table, *args):
            events.append(table)
            record(table, *args)
            raise RuntimeError("unexpected error in observer")

        with patch.object(Alignment, "record", fail), self.assertRaisesRegex(RuntimeError, "observer"):
            compare(drawing("'blue'"), drawing("'red'"))
        self.assertTrue(events)
        self.assertFalse(events[0]._ids)

    def test_malformed_context_cannot_smuggle_values(self):
        report = compare(drawing("'hot'"), drawing("'cold'"))
        d = report["items"][0]["textDelta"]
        d["changed"] = "bad-content"
        parsed = json.loads(context_json(report))
        self.assertEqual(parsed["items"][0]["textDelta"], dict(comparison="unknown"))
        d.update(comparison="bad-content", changed=[0, 1])
        self.assertNotIn("bad-content", str(context_json(report)))
