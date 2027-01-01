"""Only explicit same-file role evidence can route an auxiliary call."""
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
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_handle_protocol import FILE, source
from tests.test_handle_typestate import FACT, TABLE, HELPERS, solve
from tests.test_review_contract import record


QUESTION = "handle-observations"
OPTIONS = dict(TABLE, classify="markers")
TEXT = source("x = newpen(2345); dip(x); draw(x); spare(x)", HELPERS)
HITS = ("newpen(2345)", "dip(x)", "draw(x)", "spare(x)")


def analyze(text=TEXT, points=HITS, *, options=OPTIONS):
    hits = [record(FILE, text, item) for item in points]
    return review(None, {FILE:text.encode()}, hits, whole_match=True, facts=FACT, contract=options)


def fact(item):
    return item["after"]["facts"][FACT]


class MarkerRoles(TestCase):
    def test_source_calls_are_never_dropped_from_the_report(self):
        report = analyze()
        old = deepcopy(report)
        self.assertEqual([fact(row)["comparison"] for row in report["items"]],
                         ["support", "support", "absent", "unknown"])
        self.assertEqual(len(select(report, "handle-state")[0]), 3)
        items, counts = select(report, QUESTION)
        self.assertEqual(items, [report["items"][3]])
        self.assertEqual((counts["supporting"], counts["answered"], counts["selected"]), (2, 1, 1))
        self.assertEqual(json.loads(context_json(report, queue=QUESTION))["queue"], counts)
        self.assertEqual(report, old)
        self.assertNotIn("2345", json.dumps(report))
        self.assertNotIn("newpen", json.dumps(report))
        previous = analyze(options=TABLE)
        self.assertEqual(fact(previous["items"][2]), fact(report["items"][2]))
        self.assertEqual(len(select(previous, QUESTION)[0]), 3)

    def test_binding_failures_helpers_and_real_observations_stay(self):
        for text, mark in ((TEXT.replace("dip(x)", "x.dip(x)"), "x.dip(x)"),
                           (TEXT.replace("dip(x)", "dip(x,x)"), "dip(x,x)"),
                           (TEXT.replace("dip(x)", "ready(x,x)"), "ready(x,x)"),
                           (TEXT.replace("def dip(v): pass", "def dip(v): rinse(v)"), "dip(x)"),
                           (TEXT.replace("dip(x)", "rinse(x)"), "draw(x)"),
                           (TEXT.replace("dip(x)", "missing(x)"), "missing(x)")):
            with self.subTest(mark=mark):
                report = analyze(text, [mark])
                self.assertEqual(select(report, QUESTION)[0], report["items"])
        for bad in ("all", True, 1, []):
            self.assertEqual(solve(TEXT, classify=bad)["reason"], "invalid_input")

    def test_role_evidence_and_missing_positions(self):
        original = analyze()
        for mutate in (lambda f: f["marker"].pop("declaration"),
                       lambda f: f["marker"].update(operation=False),
                       lambda f: f["marker"].update(role="use"),
                       lambda f: f.update(assumptions=["other"]),
                       lambda f: f["marker"].update(actual=f["marker"]["call"])):
            report = deepcopy(original)
            transition = report["items"][1]
            mutate(fact(transition))
            self.assertIn(transition, select(report, QUESTION)[0])
        original["sourceErrors"].append({"error":"missing"})
        self.assertEqual(select(original, QUESTION)[0], original["items"])

    def test_paired_context_needs_consistent_roles(self):
        before = source("x = newpen(2); dip(x); draw(x)", HELPERS)
        changed = before.replace("dip(x)", "rinse(x)")
        data = review({FILE:before.encode()}, {FILE:changed.encode()},
                      [record(FILE, changed, "rinse(x)")],
                      before_records=[record(FILE, before, "dip(x)")],
                      pair_by_context=True, whole_match=True, facts=FACT, contract=OPTIONS)
        items, counts = select(data, QUESTION)
        self.assertEqual(counts["supporting"], 0)
        self.assertEqual(len(items), 1)
        self.assertEqual(fact(items[0])["marker"]["role"], "transition")

    def test_cli_requires_complete_matches_and_opt_in(self):
        parser = argparse.ArgumentParser()
        review_cli.add_review(parser.add_subparsers())
        with TemporaryDirectory() as temp:
            file = Path(temp)/"marks.json"
            file.write_text(json.dumps([record(FILE, TEXT, h) for h in HITS]), encoding="utf-8")
            def parse(opts):
                return parser.parse_args(["review", "--after", str(file), "--match", "--queue", QUESTION,
                                          "--format", "context", "--facts", FACT,
                                          "--contract", json.dumps(opts), "--", FILE])
            params = parse(TABLE)
            with self.assertRaisesRegex(ValueError, "classification"):
                params.run(params)
            pair = GitPair(None, "2"*40, {}, {FILE: TEXT.encode()})
            with patch("jstring.git_snapshot.read_pair", return_value=pair), patch(
                    "jstring.review_cli._write_output") as write:
                params = parse(OPTIONS)
                params.run(params)
                self.assertEqual(json.loads(write.call_args.args[0])["queue"]["supporting"], 2)
