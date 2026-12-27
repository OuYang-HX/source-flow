"""Selected facts beyond strings, compared and handed off without literal values."""
import json
import unittest

from jstring import Inspector
from jstring.review import review
from jstring.review_context import context_pages
from jstring.review_cli import _encode_report


def selection(data, expr):
    offset = data.rindex(expr)
    record = {"text": expr.decode(), "range": {"byteOffset": {"start": offset, "end": offset + len(expr)}}}
    return dict(record, file="layout.py", ruleId="layout", metaVariables={"single": {"X": record}})


class FactReviewTests(unittest.TestCase):
    def test_local_arithmetic_without_a_string_query(self):
        old = b"def render():\n    pad = 2\n    width = pad * 2\n    draw(width)\n"
        new = old.replace(b"= 2", b"= 5")
        files = {"layout.py": old}
        opts = dict(captures="X", facts="value,symbols", include_values=True)
        record = selection(new, b"width")
        result = review(files, {"layout.py": new}, [record], **opts)
        item, = result["items"]
        self.assertEqual(result["schemaVersion"], 2)
        self.assertEqual(item["status"], "impacted")
        self.assertIn("value-changed", item["reasons"])
        self.assertEqual(item["before"]["facts"]["value"]["value"], 4)
        self.assertEqual(item["after"]["facts"]["value"]["value"], 10)
        self.assertEqual(item["after"]["facts"]["symbols"]["symbols"][0]["name"], "width")
        same = review(files, files, [record], before_records=[record], **opts)
        self.assertEqual(same["summary"]["needsReview"], 0)

    def test_redaction_of_literals_and_nested_object_keys(self):
        expr = b'{"file": "private label", "byteOffset": 5, "options": [True, None]}'
        src = b"draw(" + expr + b")"
        files = {"layout.py": src}
        record = selection(src, expr)
        full = review(None, files, [record], captures="X", facts="value", include_values=True)
        self.assertIn("private label", json.dumps(full))
        self.assertNotIn(b"private label", b"".join(context_pages(full)))
        same = review(files, files, [record], captures="X", facts="value")
        self.assertEqual(same["summary"]["needsReview"], 0)
        self.assertNotIn("private label", json.dumps(same))

    def test_definition_order_counts_as_a_module_edit(self):
        first = b"def width(): return 2\n"
        second = b"def width(): return 3\n"
        result = review({"ui.py": first + second}, {"ui.py": second + first})
        self.assertTrue(any(item["ruleId"] == "file" and item["needsReview"] for item in result["items"]))

    def test_return_forms(self):
        for file, src, name, expected in [
            ("ui.rs", "fn width() -> i32 { 12 }", "width", [12]),
            ("ui.rs", "fn width(wide:bool) -> i32 { if wide { return 12; } 7 }", "width", [12, 7]),
            ("Ui.java", "class Ui { IntSupplier gap = () -> 12; }", "12", [12]),
            ("ui.go", "package ui; func width()(size int) { return }", "width", None),
        ]:
            with self.subTest(file=file):
                result = Inspector({file: src}).at_position(file, 1, src.index(name) + 1, facts="value", unit=True)
                fact = result["facts"]["value"]
                self.assertEqual(fact["complete"], expected is not None)
                self.assertEqual(fact.get("value"), expected)

    def test_known_and_unknown_function_returns(self):
        a = b"def width(compact):\n    gap = 4\n    if compact:\n        return gap * 2\n    return gap\n"
        b = a.replace(b"gap = 4", b"gap = 6")
        report = review({"layout.py": a}, {"layout.py": b}, facts="all", include_values=True)
        item, = report["items"]
        self.assertEqual(item["before"]["facts"]["value"]["value"], [8, 4])
        self.assertEqual(item["after"]["facts"]["value"]["value"], [12, 6])
        self.assertIn("value-changed", item["reasons"])
        self.assertEqual(len(json.loads(next(context_pages(report)))["items"]), 1)
        data = {"layout.py": a.replace(b"gap * 2", b"compact")}
        item, = review(data, data, facts="all")["items"]
        self.assertEqual(item["status"], "unresolved")
        value = item["after"]["facts"]["value"]
        self.assertFalse(value["complete"])
        self.assertNotIn("value", value)

    def test_cross_file_string_evidence_preserved_in_value_mode(self):
        src = b'import labels\ndraw(labels.TITLE)\n'
        base = {"layout.py": src, "labels.py": b'TITLE = "First"'}
        head = {**base, "labels.py": b'TITLE = "Second"'}
        report = review(base, head, [selection(src, b"labels.TITLE")], captures="X", facts="value")
        item, = report["items"]
        self.assertEqual(item["status"], "impacted")
        self.assertIn("value-changed", item["reasons"])
        self.assertNotIn("Second", json.dumps(report))
        self.assertEqual(item["after"]["facts"]["value"]["explanation"]["steps"][0]["file"], "labels.py")

    def test_no_mix_of_records_and_native_options(self):
        with self.assertRaises(ValueError):
            review(None, {}, captures="X")
        with self.assertRaises(ValueError):
            review(None, {}, facts="syntax,unsupported")
        with self.assertRaisesRegex(ValueError, "limit"):
            Inspector({"a.py": "x"}).at_many("a.py", [(0, 1)] * 2049)

    def test_report_byte_limit_includes_lf_and_unicode(self):
        result = review(None, {"界面.py": b"def draw(): return True"}, facts="all")
        raw = _encode_report(result, None)
        self.assertEqual(json.loads(raw), result)
        self.assertEqual(_encode_report(result, len(raw)), raw)
        with self.assertRaisesRegex(ValueError, "report byte limit"):
            _encode_report(result, len(raw) - 1)

    def test_sql_syntax_in_inspection_and_review(self):
        src = b"SELECT width, height FROM panel WHERE enabled = 1 ORDER BY width;"
        files = {"view.sql": src}
        info = Inspector(files).at_position("view.sql", 1, 8, facts="syntax")
        statement, = info["facts"]["syntax"]["query"]["statements"]
        self.assertEqual(len(statement["projections"]), 2)
        self.assertTrue(statement["where"])
        changed = {"view.sql": src.replace(b"width, height", b"width")}
        report = review(files, changed, facts="syntax")
        self.assertIn("syntax-changed", report["items"][0]["reasons"])

    def test_numeric_precision_and_mutation_are_not_assumed(self):
        cases = [
            ("ui.java", "class Ui { void f() { byte gap = 3; draw(gap); } }"),
            ("ui.py", "def render(x):\n    gap = 1\n    if x:\n        gap = 4\n    draw(gap)"),
            ("ui.js", "function render() { let gap = 2; gap++; draw(gap); }"),
        ]
        for file, src in cases:
            with self.subTest(file=file):
                start = src.rindex("gap")
                item = Inspector({file: src}).at(file, start, start + 3, facts="value")
                self.assertFalse(item["facts"]["value"]["complete"])
