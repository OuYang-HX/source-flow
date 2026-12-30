"""Structural C++ queries retain possible reference writes as explicit unknowns."""
from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason
from jstring.direct_calls import IndexLimit
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record
from tests.test_snapshot_components import request

FILE = "Brush.cpp"
BASE = dict(selection="argument", resolution="direct-names", boundary="snapshot", returns="expressions")
TRACK = dict(BASE, effects="scalar-writes")


def make(code, text, options=TRACK):
    start = code.encode().index(b"mark(") + 5
    return replace(request(code, text, file=FILE, argument=True),
                   start=start, end=start + len(text.encode()), contract=options)


def drawing(body):
    return "void design(int x, int y) { " + body + " }"


class ScalarWriteTests(TestCase):
    def test_solutions_are_opt_in_and_evidence_is_not_shared(self):
        for body, expr, answer in (
            ("int width = 8; tint(y); mark(width + 9);", "width + 9", "literal-only"),
            ("int previous = y; tint(y); mark(previous);", "previous", "parameter-component"),
            ("tint(y); int next = x + 2; mark(next);", "next", "parameter-component"),
            ("mark(y); tint(y);", "y", "parameter-component"),
        ):
            with self.subTest(body=body):
                code = drawing(body)
                view = Inspector({FILE: code})
                old, new = make(code, expr, BASE), make(code, expr)
                before, first, second, again = view.decide_many([old, new, new, old])
                self.assertEqual(before, again)
                self.assertEqual(before.reason, Reason.UNSUPPORTED)
                self.assertEqual(first.reason, Reason.SOLVED, first.diagnostics)
                self.assertEqual(first, second)
                graph = first.answer["facts"]["argument_sources"]
                self.assertEqual(graph["comparison"], answer)
                site, = graph["independentCalls"]
                where = site["byteOffset"]
                self.assertEqual(code[where["start"]:where["end"]], "tint(y)")
                graph["independentCalls"].clear()
                self.assertEqual(len(second.answer["facts"]["argument_sources"]["independentCalls"]), 1)

    def test_possible_writes_are_never_summarized_as_safe(self):
        for body in (
            "tint(y); mark(y);",
            "tint(x); int y0 = x; int previous = y0; mark(previous);",
            "int b = y; tint(b); mark(b + 1);",
            "int &b = y; tint(b); mark(y);",
            "if (x) tint(x); mark(y);",
            "for (;;) { mark(y); tint(y); }",
            "save(y); tint(x); mark(y);",
        ):
            expr = body.partition("mark(")[2].partition(")")[0]
            code = drawing(body)
            with self.subTest(body=body):
                result = Inspector({FILE: code}).decide(make(code, expr))
                self.assertEqual(result.reason, Reason.UNSUPPORTED, result)
                fact = result.answer["facts"]["argument_sources"]
                self.assertEqual(fact["nodes"], [])
                self.assertNotIn("independentCalls", fact)

    def test_missing_scope_or_budget(self):
        code = drawing("tint(x); mark(y);")
        item = make(code, "y")
        extra = {FILE: code, "Side.cpp": "void tint(int &width) {}"}
        self.assertEqual(Inspector(extra).decide(item).reason, Reason.UNSUPPORTED)
        with patch("jstring.argument_native._pass_by_value", side_effect=IndexLimit()):
            self.assertEqual(Inspector({FILE: code}).decide(item).reason, Reason.EXHAUSTED)
        with patch("jstring.native_borrows.independent", side_effect=TypeError("unexpected")):
            with self.assertRaisesRegex(TypeError, "unexpected"):
                Inspector({FILE: code}).decide(item)

    def test_contract_shape_and_language(self):
        code = drawing("tint(x); mark(y);")
        view = Inspector({FILE: code})
        for key in ("resolution", "selection"):
            opt = TRACK.copy()
            opt.pop(key)
            self.assertEqual(view.decide(make(code, "y", opt)).reason, Reason.INVALID_INPUT)
        for bad in (True, "any", [], 0):
            self.assertEqual(view.decide(make(code, "y", dict(TRACK, effects=bad))).reason, Reason.INVALID_INPUT)
        py = "def line(x): mark(x)"
        item = replace(request(py, "x", argument=True), contract=TRACK)
        self.assertEqual(Inspector({"a.py": py}).decide(item).reason, Reason.UNSUPPORTED)

    def test_context_stays_pending(self):
        code = drawing("tint(x); mark(y + 731);")
        data = {FILE: code.encode()}
        matches = [record(FILE, code, "y + 731")]
        report = review(data, data, matches, before_records=matches, captures="X",
                        facts="argument_sources", contract=TRACK)
        self.assertEqual(report["summary"]["needsReview"], 1)
        page = context_json(report)
        self.assertNotIn(b"731", page)
        fact = json.loads(page)["items"][0]["after"]["facts"]["argument_sources"]
        self.assertEqual(fact["effects"], "scalar-writes")
        self.assertEqual(fact["independentCalls"], 1)
