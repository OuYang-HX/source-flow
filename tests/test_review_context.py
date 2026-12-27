import json
import unittest
from unittest.mock import patch

from jstring.engine import Evaluator
from jstring.review import review
from jstring.review_context import context_json, context_pages


def record(path):
    word = '"临时标题"'
    source = f"caption({word})"
    end = len(source.encode())
    capture = {"text": word, "range": {"byteOffset": {"start": 8, "end": end - 1}}}
    return {"file": path, "ruleId": "label", "text": source,
            "range": {"byteOffset": {"start": 0, "end": end}},
            "metaVariables": {"single": {"TITLE": capture}}, "lines": "do not include"}


class ReviewContextTests(unittest.TestCase):
    def setUp(self):
        self.rows = [record(f"界面/{i}.py") for i in range(12)]
        self.files = {r["file"]: r["text"].encode() for r in self.rows}

    def test_all_pages_bounded_and_ordered_without_values_or_source(self):
        report = review(None, self.files, self.rows, captures="TITLE", include_values=True)
        report.update(base=None, head="f" * 40)
        pages = list(context_pages(report, max_bytes=1160))
        self.assertEqual(pages[0], context_json(report, max_bytes=1160))
        self.assertGreater(len(pages), 1)
        names = []
        for packet in pages:
            self.assertLessEqual(len(packet), 1160)
            self.assertTrue(packet.endswith(b"\n"))
            self.assertNotIn("临时标题".encode(), packet)
            self.assertNotIn(b"do not include", packet)
            data = json.loads(packet)
            self.assertEqual(data["offset"], len(names))
            self.assertEqual(data["head"], report["head"])
            names.extend(r["file"] for r in data["items"])
            self.assertEqual(data["omitted"], len(self.rows) - len(names))
        self.assertEqual(names, list(self.files))
        self.assertIn("临时标题", report["items"][0]["after"]["values"][0])

    def test_overflow_does_not_cut_a_row(self):
        report = review(None, self.files, self.rows, captures="TITLE")
        for budget, message in [(10, "summary"), (300, "review item")]:
            with self.subTest(budget=budget), self.assertRaisesRegex(ValueError, message):
                context_json(report, max_bytes=budget)

    def test_one_evaluation_per_file_for_identical_snapshots(self):
        with patch.object(Evaluator, "at_many", autospec=True, side_effect=Evaluator.at_many) as calls:
            report = review(self.files, self.files, self.rows, captures="TITLE")
        self.assertEqual(calls.call_count, len(self.files))
        page, = context_pages(report)
        self.assertEqual(json.loads(page)["items"], [])
        self.assertEqual(json.loads(page)["omitted"], 0)

    def test_duplicate_positions_and_bad_parameters(self):
        row = self.rows[0]
        report = review(self.files, self.files, [row, row], captures="TITLE")
        self.assertEqual(report["summary"]["byStatus"], {"unpaired": 2})
        for bad in (None, [], {"label": None}, {"label": 1}, "$"):
            with self.subTest(captures=bad), self.assertRaises(ValueError):
                review(None, {}, [], captures=bad)
        with self.assertRaises(ValueError):
            review(None, {}, [], captures="TITLE", max_records=0)
