"""A selected SQLite scalar is conditional on every result column being closed."""
from unittest import TestCase
from unittest.mock import patch
import json

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record

BASE = dict(dialect="sqlite", builtins="standard")
CONTRACT = dict(BASE, projection="selected")
FILE = "Shapes.sql"


def locate(source, token, contract=CONTRACT):
    data = source.encode()
    start = data.index(token.encode())
    return Request(FILE, start, start + len(token.encode()), "sql_logic", contract)


def result(source, expr, contract=CONTRACT):
    return Inspector({FILE: source}).decide(locate(source, expr, contract))


class SelectedColumnTests(TestCase):
    def test_ordinal_evidence_and_alias(self):
        code = "-- 页\nSELECT 8, 6 + 3 AS width_2, NULL AS shade;"
        view = Inspector({FILE: code})
        for text, ordinal, token, expected in (
            ("8", 1, "8", 8), ("6 + 3", 2, "6 + 3", 9), ("6 + 3 AS width_2", 2, "6 + 3", 9),
            ("NULL AS shade", 3, "NULL", None),
        ):
            with self.subTest(text=text):
                reply = view.decide(locate(code, text))
                self.assertEqual(reply.reason, Reason.SOLVED, reply.diagnostics)
                fact = reply.answer["facts"]["sql_logic"]
                self.assertEqual((fact["value"], fact["ordinal"], fact["columns"]), (expected, ordinal, 3))
                self.assertEqual(fact["assumptions"], CONTRACT)
                span = fact["evidence"][1]["byteOffset"]
                self.assertEqual(code.encode()[span["start"]:span["end"]], token.encode())
        self.assertNotEqual(view.decide(locate(code, "6 + 3", BASE)).reason, Reason.SOLVED)

    def test_closed_builtins_cases_and_null(self):
        for text, value in (("4/0", None), ("-8%3", -2), ("NOT (NULL IS NULL)", 0),
                            ("ifnull(NULL, 7)", 7), ("CASE WHEN 2>3 THEN 1 ELSE 4 END", 4)):
            code = "SELECT 9 AS first_col, " + text + " AS second_col, 1;"
            with self.subTest(text=text):
                answer = result(code, text)
                self.assertEqual(answer.reason, Reason.SOLVED, answer.diagnostics)
                self.assertEqual(answer.answer["facts"]["sql_logic"]["value"], value)

    def test_unknown_sibling_or_scope_blocks_the_entire_answer(self):
        for suffix in (", shade", ", count(*)", ", current_date", ", missing(1)",
                       ", (SELECT 1)", ", CASE WHEN 1 THEN 1 ELSE x END",
                       " FROM shapes", " WHERE TRUE", " UNION SELECT 8",
                       " /* inner */ AS width", " width", " AS \"has space\"",
                       " AS paint; SELECT 1", ", 9007199254740992", ", 1AND 2"):
            with self.subTest(suffix=suffix):
                self.assertNotEqual(result("SELECT 4+3" + suffix + ";", "4+3").reason, Reason.SOLVED)
        for code in ("-- comment\rSELECT 4+3;", "SELECT 4+3AS width;", "SELECT 4+3, 1; SELECT 4;"):
            self.assertNotEqual(result(code, "4+3").reason, Reason.SOLVED)
        self.assertEqual(result("SELECT 4+3 AS width, 8;", "4").reason, Reason.INVALID_INPUT)
        self.assertEqual(result("SELECT 4+3, 8;", "SELECT 4+3, 8;").reason, Reason.INVALID_INPUT)

    def test_limits_contract_and_unexpected_error(self):
        code = "SELECT " + ", ".join(str(i) for i in range(17)) + ";"
        self.assertEqual(result(code, "0").reason, Reason.EXHAUSTED)
        for contract in ({"projection": "selected"}, dict(BASE, projection=1), dict(BASE, projection="all")):
            self.assertEqual(result("SELECT 1;", "1", contract).reason, Reason.INVALID_INPUT)
        with patch("jstring.sqlite_columns._expr", side_effect=ValueError("not a supported refusal")):
            with self.assertRaisesRegex(ValueError, "supported refusal"):
                result("SELECT 1;", "1")

    def test_review_reports_column_but_never_the_value_by_default(self):
        src = "SELECT 1, 672 + 83 AS width;"
        data = {FILE: src.encode()}
        matches = [record(FILE, src, "672 + 83")]
        report = review(data, data, matches, before_records=matches, whole_match=True,
                        facts="sql_logic", contract=CONTRACT)
        item, = report["items"]
        self.assertTrue(item["needsReview"])
        self.assertNotIn("value", item["after"]["facts"]["sql_logic"])
        context = context_json(report)
        fact = json.loads(context)["items"][0]["after"]["facts"]["sql_logic"]
        self.assertEqual((fact["ordinal"], fact["columns"]), (2, 2))
        self.assertTrue(fact["conditional"])
        self.assertNotIn(b"755", context)
