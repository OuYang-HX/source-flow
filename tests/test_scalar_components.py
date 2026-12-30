"""Combine C++ local reference evidence with aligned caller arguments."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_local_components import rows, span
from tests.test_review_contract import record

FILE = "ink.cpp"
OPTIONS = dict(boundary="snapshot", returns="expressions", selection="argument", resolution="direct-names",
               effects="scalar-aliases")


def answer(source, operand, opt=OPTIONS):
    start = source.encode().index(b"mark(") + 5
    item = Request(FILE, start, start+len(operand.encode()), "argument_sources", opt)
    return Inspector({FILE: source}).decide(item)


class ScalarComponents(TestCase):
    def test_writes_and_reference_evidence(self):
        src = ("int stroke(int width) { int &a = width; int &b = a; int saved = b; "
               "tint(a); b = 12; return mark(saved + a); }")
        operand = "saved + a"
        graph = rows(answer(src, operand))
        self.assertEqual(graph["comparison"], "parameter-component")
        self.assertEqual((graph["openParameters"], graph["invocations"]), (1, 0))
        self.assertEqual(graph["nodes"][0]["kind"], "scalar-sources")
        self.assertEqual([span(src, r["site"]) for r in graph["nodes"] if r["kind"] == "literal"], ["12"])
        events = graph["nodes"][0]["events"]
        self.assertEqual([span(src, e) for e in events if e["role"] == "alias"], ["a", "width", "b", "a"])
        self.assertEqual(answer(src.replace("b = 12;", ""), operand).reason, Reason.UNSUPPORTED)
        self.assertEqual(answer(src, operand, dict(OPTIONS, effects="scalar-writes")).reason, Reason.UNSUPPORTED)

    def test_two_related_caller_arguments(self):
        source = ("int paint(int x, int y) { int &alias = y; return mark(x - alias); } "
                  "int rim(int a) { return paint(a, 1); } int ring(int b) { return paint(2, b); }")
        operand = "x - alias"
        graph = rows(answer(source, operand))
        self.assertEqual((graph["comparison"], graph["invocations"]), ("parameter-component", 2))
        self.assertEqual(rows(answer(source + " int fixed() { return paint(3, 4); }", operand))["comparison"], "mixed")
        self.assertEqual(answer(source + " int cycle(int c) { return paint(c, c++); }", operand).reason,
                         Reason.UNSUPPORTED)

    def test_possible_changes_and_limits(self):
        for body in ("int &a = x; tint(a);", "int &a = x; tint(x); a = 2; blend(1);",
                     "int *p = &x;", "int &a = x; if (a) x = 0;"):
            with self.subTest(body=body):
                result = answer("int plot(int x) { " + body + "return mark(x); }", "x")
                self.assertEqual(result.reason, Reason.UNSUPPORTED)
                self.assertEqual(rows(result)["nodes"], [])
        src = "int plot(int x) { return mark(9); }"
        self.assertEqual(rows(answer(src, "9"))["indexUsed"], False)
        with patch("jstring.scalar_components.trace", side_effect=TypeError("bug")):
            with self.assertRaisesRegex(TypeError, "bug"):
                answer(src, "9")

    def test_model_context_omits_values_and_exposes_a_limited_summary(self):
        src = "int plot(int x) { int &local = x; local = 87654; return mark(x); }"
        data = {FILE: src.encode()}
        records = [record(FILE, src, "x")]
        report = review(data, data, records, before_records=records, captures="X",
                        facts="argument_sources", contract=OPTIONS)
        page = context_json(report)
        self.assertNotIn(b"87654", page)
        brief = json.loads(page)["items"][0]["after"]["facts"]["argument_sources"]
        self.assertEqual((brief["effects"], brief["aliasEvents"]), ("scalar-aliases", 2))
        self.assertTrue(brief["conditional"])
