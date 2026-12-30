"""The opt-in explanation never sends values or changes the pending queue."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from jstring.review import review
from jstring.review_context import context_json, context_pages
from jstring.review_difference import brief
from tests.test_review import rows
from tests.test_review_contract import record
from tests.test_snapshot_components import SNAPSHOT


class ReviewSourceDetails(TestCase):
    def compare(self, old, new, records, **options):
        plain = review(old, new, records, **options)
        expanded = review(old, new, records, **options, explain_differences=True)
        pending = review(old, new, records, **options, explain_differences=True, pending_only=True)
        stripped = deepcopy(expanded)
        self.assertTrue(stripped.pop("explainDifferences"))
        for item in stripped["items"]:
            item.pop("difference", None)
        self.assertEqual(stripped, plain)
        self.assertEqual(list(context_pages(expanded)), list(context_pages(pending)))
        self.assertEqual(pending, dict(expanded, pendingOnly=True,
                                      items=[i for i in expanded["items"] if i["needsReview"]]))
        return expanded, json.loads(context_json(pending))

    def test_unchanged_read_points_to_changed_definition(self):
        old = {"panel.py": b'import labels\ncaption(labels.TITLE)\n',
               "labels.py": b'TITLE = "Maple"\n'}
        for rhs, kind in ((b'"Oak"', "result"), (b"'Maple'", "unmapped")):
            new = {**old, "labels.py": b'TITLE = ' + rhs + b'\n'}
            report, context = self.compare(old, new, rows(new), captures="TITLE")
            item, = report["items"]
            observed = item["difference"]
            self.assertEqual(observed, context["items"][0]["difference"])
            self.assertEqual((observed["kind"], observed["role"]), (kind, "proof"))
            for side in ("before", "after"):
                self.assertEqual(observed[side]["file"], "labels.py")
            self.assertNotIn("Oak", json.dumps(context))
            self.assertNotIn("Maple", json.dumps(context))
        moved = {**old, "labels.py": b'# drawing\n' + old["labels.py"]}
        report, context = self.compare(old, moved, rows(moved), captures="TITLE")
        self.assertEqual(context["items"], [])
        self.assertNotIn("difference", report["items"][0])

    def test_compact_sources_and_exact_before_after_positions(self):
        old = ("def paint(v): return v\ndef more(x): return x+2\n"
               "def draw(n): return paint(more(n))\ndef start(): return draw(8)\n")
        new = old.replace("draw(8)", "draw(9)")
        opt = dict(captures="X", facts="argument_sources", contract=dict(SNAPSHOT, selection="argument"),
                   before_records=[record("a.py", old, "more(n)")])
        full, page = self.compare({"a.py": old.encode()}, {"a.py": new.encode()},
                                 [record("a.py", new, "more(n)")], **opt)
        item, = page["items"]
        self.assertTrue(full["items"][0]["needsReview"])
        self.assertEqual(item["difference"]["fact"], "argument_sources")
        self.assertEqual(item["difference"]["kind"], "unmapped")
        for side, src, leaf in (("before", old, "8"), ("after", new, "9")):
            summary = item[side]["facts"]["argument_sources"]
            self.assertEqual((summary["selection"], summary["invocations"], summary["openParameters"]),
                             ("argument", 1, 0))
            self.assertEqual(summary["comparison"], "literal-only")
            self.assertEqual(summary["dataLeaves"]["omitted"], 0)
            text = [src[q["byteOffset"]["start"]:q["byteOffset"]["end"]] for q in summary["dataLeaves"]["sites"]]
            self.assertCountEqual(text, ["2", leaf])

    def test_preview_limit_and_synthetic_literal_keys(self):
        src = "def panel(x): return paint(1+2+3+4+x)\n"
        files = {"a.py": src.encode()}
        matches = [record("a.py", src, "1+2+3+4+x")]
        full, page = self.compare(files, files, matches, before_records=matches, captures="X",
                                 facts="argument_sources", contract=dict(boundary="function", selection="argument"))
        self.assertNotIn("difference", full["items"][0])
        head = page["items"][0]["after"]["facts"]["argument_sources"]
        leaves = head["dataLeaves"]
        self.assertEqual((len(leaves["sites"]), leaves["omitted"]), (3, 2))
        self.assertEqual(leaves["sites"][0]["kind"], "parameter")
        where = dict(file="a.py", byteOffset=dict(start=0, end=2, text="private"), literal="hidden")
        short = brief(dict(kind="evidence", role="proof", before=where, after=where, secret=1))
        for word in ("private", "hidden", "secret"):
            self.assertNotIn(word, json.dumps(short))

    def test_opt_in_and_unpaired(self):
        with self.assertRaises(ValueError):
            review(None, {}, explain_differences=True)
        with self.assertRaises(TypeError):
            review({}, {}, explain_differences=1)
        new = {"a.py": b'caption("Oak")\n'}
        with patch("jstring.review_difference.difference", side_effect=AssertionError):
            report, ctx = self.compare({}, new, rows(new), before_records=[], captures="TITLE")
        self.assertNotIn("difference", ctx["items"][0])
        self.assertEqual(report["items"][0]["status"], "added")
        with self.assertRaises(ValueError):
            brief(dict(kind="result", role="selection", fact="secret"))

    def test_unavailable_and_invalid_locations_do_not_escape(self):
        pair = dict(kind="unmapped", role="evidence")
        for where in (dict(file="../a", byteOffset=dict(start=0, end=3)),
                      dict(file="a", byteOffset=dict(start=True, end=3)), {}):
            with self.assertRaises(ValueError):
                brief(dict(pair, before=where, after=where))
