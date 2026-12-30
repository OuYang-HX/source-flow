"""Only proven unchanged arithmetic selections can be skipped."""
import argparse
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from jstring.review import review
from jstring.review_cli import add_review
from jstring.review_context import context_json, context_pages


CODE = b"def lesson():\n    total = 5 + 2\n    return total\n"
BASE = {"lesson.py": CODE}
HEAD = {"lesson.py": CODE.replace(b"+", b"-")}


def selections(code=CODE):
    start = code.rindex(b"total")
    capture = {"text": "total", "range": {"byteOffset": {"start": start, "end": start + 5}}}
    return [dict(capture, file="lesson.py", ruleId=rule, metaVariables={"single": {"X": capture}})
            for rule in ("sum", "difference")]


class PendingTests(unittest.TestCase):
    def check_reports(self, *args, **kwargs):
        full = review(*args, **kwargs)
        self.assertNotIn("pendingOnly", full)
        self.assertEqual(json.dumps(full), json.dumps(review(*args, **kwargs, pending_only=False)))
        pending = review(*args, **kwargs, pending_only=True)
        rows = [row for row in full["items"] if row["needsReview"]]
        self.assertEqual(pending, dict(full, pendingOnly=True, items=rows))
        return pending

    def test_strict_flag(self):
        for value in (0, 1, None, "false", []):
            with self.assertRaises(TypeError):
                review(BASE, HEAD, pending_only=value)

    def test_no_render_for_unchanged(self):
        with patch("jstring.review._Site.render", side_effect=AssertionError):
            result = review(BASE, BASE, selections(), captures="X", facts="value,symbols",
                            pending_only=True)
        self.assertEqual(result["items"], [])
        self.assertEqual(result["summary"], {"total": 2, "needsReview": 0,
                                             "byStatus": {"unchanged": 2}})

    def test_records(self):
        self.check_reports(None, BASE, selections(), captures="X")
        self.check_reports(BASE, BASE, selections() * 2, captures="X")
        unknown = CODE.replace(b"5 + 2", b"input_number")
        source = {"lesson.py": unknown}
        result = self.check_reports(source, source, selections(unknown), captures="X")
        self.assertEqual(result["summary"]["byStatus"], {"unresolved": 2})
        for full in (True, False):
            result = self.check_reports(BASE, HEAD, selections(), before_records=selections(),
                                        captures="X", facts="value,symbols", include_values=full)
            reasons = [row[side]["facts"]["value"]["reasons"] for row in result["items"]
                       for side in ("before", "after")]
            self.assertEqual(len(set(map(id, reasons))), 4)

    def test_units_errors_and_cli_pages(self):
        before = {f"lesson{i}.py": CODE for i in range(9)}
        after = {file: code if i % 2 else code.replace(b"+", b"-")
                 for i, (file, code) in enumerate(before.items())}
        broken = dict(after, **{"extra.py": b"def extra(): return 8+\n"})
        self.assertTrue(self.check_reports(before, broken, facts="syntax")["sourceErrors"])
        report = review(before, after, facts="syntax")
        report.update(base="a", head="b")
        self.assertEqual(report["summary"]["byStatus"]["unchanged"], 4)
        pages = list(context_pages(report, max_bytes=800))
        self.assertGreater(len(pages), 1)
        parser = argparse.ArgumentParser()
        add_review(parser.add_subparsers())
        pair = SimpleNamespace(before=before, after=after, base_id="a", head_id="b")
        for fmt, expected in (("context", [context_json(report, max_bytes=800)]),
                              ("context-pages", pages)):
            args = parser.parse_args(["review", "--units", "--base", "a", "--facts", "syntax",
                                      "--context-bytes", "800", "--format", fmt, *before])
            with patch("jstring.git_snapshot.read_pair", return_value=pair), \
                    patch("jstring.review.review", wraps=review) as compare, \
                    patch("jstring.review_cli._write_output") as write:
                self.assertEqual(args.run(args), 0)
                self.assertIs(compare.call_args.kwargs["pending_only"], True)
                self.assertEqual([c.args[0] for c in write.call_args_list], expected)
