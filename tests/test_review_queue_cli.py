"""Exercise the actual argument parser, report producer and page encoding."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from jstring import review_cli
from jstring.git_snapshot import GitPair
from jstring.review_context import context_pages
from tests.test_review_contract import record
from tests.test_review_text_delta import compare, drawing


class ReviewQueueCLI(TestCase):
    def run_pair(self, expression="b and a", *, fmt="context", name="boolean-change"):
        parser = argparse.ArgumentParser()
        review_cli.add_review(parser.add_subparsers())
        path = "dots.py"
        texts = ("a and b", expression)
        files = [{path: ("def dots(a, b): return " + text + "\n").encode()} for text in texts]
        pair = GitPair("1" * 40, "2" * 40, *files)
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / key for key in ("before", "after")]
            for pos, data, text in zip(paths, files, texts, strict=True):
                pos.write_text(json.dumps(record(path, data[path].decode(), text)), encoding="utf-8")
            extra = [] if name is None else ["--queue", name]
            args = parser.parse_args([
                "review", "--base", "1" * 40, "--before", str(paths[0]), "--after", str(paths[1]),
                "--capture", "X", "--align-boolean-inputs", "--pair-by-context", "--format", fmt,
                "--facts", "boolean_outcomes", "--contract", '{"inputs":"parameters"}', *extra, "--", path])
            with patch("jstring.git_snapshot.read_pair", return_value=pair), patch(
                    "jstring.review_cli._write_output") as emit:
                args.run(args)
            return [json.loads(call.args[0]) for call in emit.call_args_list]

    def test_zero_selected_preserves_summary(self):
        baseline, = self.run_pair(name=None)
        self.assertNotIn("queue", baseline)
        self.assertEqual(len(baseline["items"]), 1)
        for fmt in ("context", "context-pages"):
            page, = self.run_pair(fmt=fmt)
            self.assertEqual(page["summary"], baseline["summary"])
            self.assertEqual(page["queue"], dict(question="boolean-change", pending=1, selected=0, deferred=1))
            self.assertEqual((page["items"], page["offset"], page["omitted"]), ([], 0, 0))

    def test_change_and_unknown_retain_redacted_items(self):
        for expr in ("a or b", "light(a, b)"):
            page, = self.run_pair(expr)
            self.assertEqual(page["queue"]["selected"], 1)
            self.assertNotIn("first", page["items"][0].get("booleanDelta", {}))
            self.assertNotIn("light(", json.dumps(page))

    def test_reject_incompatible_output(self):
        with self.assertRaisesRegex(ValueError, "--queue"):
            self.run_pair(fmt="report")
        with self.assertRaisesRegex(ValueError, "--queue"):
            self.run_pair(name="text-change")

    def test_paging_uses_selected_count_and_retains_duplicate_sites(self):
        labels = [f"draw-{i:02}" for i in range(22)]
        report = compare(drawing("'red' if light else 'ink'"), drawing("'blue' if light else 'ink'"),
                         rules=labels)
        blobs = list(context_pages(report, max_bytes=4096, queue="text-change"))
        self.assertGreater(len(blobs), 1)
        seen = []
        for blob in blobs:
            self.assertLessEqual(len(blob), 4096)
            page = json.loads(blob)
            self.assertEqual(page["offset"], len(seen))
            self.assertEqual(page["queue"]["selected"], len(labels))
            seen.extend(i["ruleId"] for i in page["items"])
            self.assertEqual(page["omitted"], len(labels)-len(seen))
        self.assertEqual(seen, [i["ruleId"] for i in report["items"]])
