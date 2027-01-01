"""Only defer choice-free literal sources. Unproved and competing inputs remain visible."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jstring import review_cli
from jstring.git_snapshot import GitPair
from jstring.review import review
from jstring.review_context import context_json, context_pages
from jstring.review_queue import select
from tests.test_review_contract import record

QUEUE = "argument-inputs"
PATH = "sketch.py"
LOCAL = dict(boundary="function", selection="argument")
CASCADE = dict(boundary="snapshot", returns="expressions", selection="argument",
               resolution="direct-names", operators="eager", callerIndex="by-name")


def source(expr):
    return f"def draw(scale):\n    shade = {expr}\n    mark(shade)\n"


def check(text, contract=LOCAL, *, old=None, paired=False, rules=("sample",)):
    def records(txt):
        return [record(PATH, txt, "shade", rule) for rule in rules]
    return review({PATH: old.encode()} if old else {}, {PATH: text.encode()}, records(text),
                  before_records=(records(old) if old else []) if paired else None, captures="X",
                  facts="argument_sources", contract=contract)


class InputQueue(TestCase):
    def test_added_paired_and_mapped(self):
        for paired in (False, True):
            for old in (None, source("'sun' + 'rise'")):
                report = check(source("'sun' + 'rise'"), old=old, paired=paired)
                prior = deepcopy(report)
                ordinary = json.loads(context_json(report))
                self.assertNotIn("queue", ordinary)
                self.assertEqual(len(ordinary["items"]), 1)
                page = json.loads(context_json(report, queue=QUEUE))
                self.assertFalse(page["items"])
                self.assertEqual(page["queue"]["deferred"], 1)
                self.assertEqual(ordinary["summary"], page["summary"])
                self.assertEqual(prior, report)

    def test_parameter_or_choice_is_not_closed(self):
        for expression, reason in [
                ("scale", "input"), ("2 if scale else 4", "choice"), ("tone(scale)", "unknown")]:
            report = check(source(expression))
            rows, counts = select(report, QUEUE)
            self.assertEqual(counts["retainedByReason"], {reason: 1})
            self.assertEqual(rows, report["items"])
            if reason == "choice":
                f = rows[0]["after"]["facts"]["argument_sources"]
                self.assertEqual(f["comparison"], "literal-only")
        report = check(source("2"), old=source("scale"), paired=True)
        self.assertEqual(select(report, QUEUE)[0], report["items"])

    def test_distinct_definitions_and_different_callers(self):
        straight = source("scale * 2") + "def small(): draw(3)\n"
        self.assertFalse(select(check(straight, CASCADE), QUEUE)[0])
        alternative = straight + "def big(): draw(9)\n"
        self.assertEqual(select(check(alternative, CASCADE), QUEUE)[1]["retainedByReason"], {"choice": 1})
        src = "def draw(scale):\n    shade = 1\n    if scale: shade = 2\n    mark(shade)\n"
        self.assertEqual(select(check(src), QUEUE)[1]["selected"], 1)

    def test_evidence_and_integrity_fail_closed(self):
        full = check(source("1 + 3"))
        self.assertFalse(select(full, QUEUE)[0])
        for edit in ("partial", "cycle", "dangling", "truncated", "errors", "unknown-kind", "open",
                     "missing-slot", "disconnected", "misplaced", "limited", "invalid-counter"):
            with self.subTest(edit=edit):
                report = deepcopy(full)
                fact = report["items"][0]["after"]["facts"]["argument_sources"]
                root = fact["nodes"][0]
                if edit == "partial":
                    fact["complete"] = False
                if edit == "cycle":
                    root["edges"][0]["to"] = 0
                if edit == "dangling":
                    root["edges"][0]["to"] = 99
                if edit == "truncated":
                    root["truncated"] = True
                if edit == "errors":
                    report["sourceErrors"] = [PATH]
                if edit == "unknown-kind":
                    root["kind"] = "partial"
                if edit == "open":
                    root["open"] = True
                if edit == "missing-slot":
                    root["edges"].clear()
                if edit == "disconnected":
                    fact["nodes"].append(deepcopy(root))
                if edit == "misplaced":
                    root["site"]["byteOffset"]["end"] += 1
                if edit == "limited":
                    report["mappingLimited"] = [PATH]
                if edit == "invalid-counter":
                    report["summary"]["total"] = True
                self.assertEqual(select(report, QUEUE)[0], report["items"])

    def test_duplicate_captures_and_offsets(self):
        report = check(source("scale"), rules=[f"r{i}" for i in range(25)])
        pages = [json.loads(blob) for blob in context_pages(report, queue=QUEUE, max_bytes=4096)]
        self.assertGreater(len(pages), 1)
        seen = []
        for page in pages:
            self.assertEqual(page["offset"], len(seen))
            self.assertEqual(page["queue"]["retainedByReason"], {"input": 25})
            seen.extend(r["ruleId"] for r in page["items"])
        self.assertEqual(seen, [r["ruleId"] for r in report["items"]])

    def test_cli_unaligned_argument_only(self):
        parser = argparse.ArgumentParser()
        review_cli.add_review(parser.add_subparsers())
        src = source("8")
        pair = GitPair(None, "2"*40, {}, {PATH: src.encode()})
        with TemporaryDirectory() as temp:
            matches = Path(temp)/"marks.json"
            matches.write_text(json.dumps(record(PATH, src, "shade")), encoding="utf-8")
            def args(contract, fmt="context"):
                return parser.parse_args([
                    "review", "--after", str(matches), "--capture", "X", "--queue", QUEUE, "--format", fmt,
                    "--facts", "argument_sources", "--contract", json.dumps(contract), "--", PATH])

            for params in (args(LOCAL, "report"), args(dict(boundary="function"))):
                with self.assertRaisesRegex(ValueError, "--queue"):
                    params.run(params)
            with patch("jstring.git_snapshot.read_pair", return_value=pair), patch(
                    "jstring.review_cli._write_output") as write:
                params = args(LOCAL)
                params.run(params)
                self.assertEqual(json.loads(write.call_args.args[0])["queue"]["deferred"], 1)
