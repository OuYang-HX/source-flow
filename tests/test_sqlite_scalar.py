"""Hand-derived SQLite scalar answers. No database dependency."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request

_SQL = {"dialect": "sqlite", "builtins": "standard"}
_FILE = "scalar.sql"


def _decision(expr, contract=_SQL, span=None):
    source = "SELECT " + expr + ";"
    start = source.index(span) if span else 0
    end = start + len(span) if span else len(source)
    return Inspector({_FILE: source}).decide(Request(_FILE, start, end, "sql_logic", contract))


class ScalarTests(unittest.TestCase):
    def known(self, expr, expected):
        for span in (None, expr):
            result = _decision(expr, span=span)
            self.assertEqual(result.reason, Reason.SOLVED, (expr, result.diagnostics))
            fact = result.answer["facts"]["sql_logic"]
            self.assertEqual(fact["assumptions"], _SQL)
            self.assertEqual((fact["rowCount"], fact["filterTruth"]), (1, "absent"))
            self.assertEqual(fact["value"], expected)
            self.assertIs(type(fact["value"]), type(expected))
            self.assertEqual(fact["kind"], "null" if expected is None else "integer")
            self.assertEqual([e["byteOffset"]["start"] for e in fact["evidence"]], [0, 7])

    def test_functions(self):
        for expr, answer in (
            ("CoAlEsCe(NULL, NULLIF(2,2), IFNULL(1/0,0),9)", 0),
            ("nullif(-3, NULL)", -3), ("coalesce(NULL, NULL)", None),
            ("iif(NULL, 6, 7)", 7), ("iif(-2, NULL, 0)", None),
            ("CASE 2 WHEN NULL THEN 1 WHEN 2 THEN 4 WHEN 2 THEN 5 END", 4),
            ("CASE WHEN NULL THEN 1 ELSE IFNULL(NULL, 2+3*4) END", 14),
            ("IFNULL(-8/3,0) + (-8%3)", -4), ("3 IS TRUE", 1),
            ("9007199254740991", 9007199254740991),
        ):
            with self.subTest(expr=expr):
                self.known(expr, answer)

    def test_predicates(self):
        for expr, answer in (
            ("NULL IN ()", 0), ("NULL NOT IN ()", 1), ("NULL IN (NULL)", None),
            ("1 NOT IN (0,NULL)", None), ("1 IN (NULL,1,2)", 1),
            ("1 NOT IN (NULL,1,2)", 0), ("1+2 IN (3,4) AND 1", 1),
            ("NOT (1 IN (0,NULL))", None), ("2 IN (NULLIF(3,3),1+1)", 1),
            ("5 BETWEEN NULL AND 4", 0), ("5 NOT BETWEEN 6 AND NULL", 1),
            ("NULL BETWEEN 0 AND 8", None), ("5 BETWEEN NULL AND 6", None),
            ("2+1 BETWEEN 3 AND 2*2 AND 0", 0), ("(2 BETWEEN 1 AND 2) = 1", 1),
            ("iif(1 NOT IN (3,4), 7, 0) BETWEEN 7 AND 8", 1),
        ):
            with self.subTest(expr=expr):
                self.known(expr, answer)

    def test_abstentions(self):
        for expr in ("iif(1,2,x)", "coalesce(0,sum(1))", "1 IN (1,missing)",
                     "1 BETWEEN 2 AND missing", "ifnull(0,1.0)", "iif(1,2)",
                     "coalesce(1)", "ifnull(1,2,3)", "nullif(1,2,3)",
                     "CASE WHEN 1 THEN 2 ELSE count(*) END", "1 FROM t",
                     "1 AS x", "1,2", "1; SELECT 2", "1 IN (SELECT 1)",
                     "9007199254740991 + 1", "9007199254740992",
                     "NOT 1 IN (2)", "1 BETWEEN 2 AND 3 = 0"):
            with self.subTest(expr=expr):
                self.assertEqual(_decision(expr).reason, Reason.UNSUPPORTED)

    def test_errors(self):
        for contract in ({}, dict(_SQL, extra=1), dict(_SQL, dialect="other"),
                         dict(_SQL, builtins=True)):
            self.assertEqual(_decision("1", contract).reason, Reason.INVALID_INPUT)
        self.assertEqual(_decision("ifnull(1,2)", span="1").reason, Reason.INVALID_INPUT)
        self.assertEqual(_decision("1+").reason, Reason.INVALID_SOURCE)
        with patch("jstring.sqlite_scalar._binary", side_effect=ValueError("internal")):
            with self.assertRaisesRegex(ValueError, "internal"):
                _decision("1+2")

    def test_limits(self):
        self.known("coalesce(" + "NULL," * 15 + "7)", 7)
        for expr in ("coalesce(" + "NULL," * 16 + "7)", "1 IN (" + "1," * 16 + "1)",
                     "(" * 25 + "1" + ")" * 25, "1" + " " * 8192,
                     "1" + "+1" * 180):
            self.assertEqual(_decision(expr).reason, Reason.EXHAUSTED)

    def test_legacy(self):
        self.assertEqual(_decision("1+2", None).reason, Reason.SOLVED)
        self.assertEqual(_decision("ifnull(NULL,2)", None).reason, Reason.INDETERMINATE)
