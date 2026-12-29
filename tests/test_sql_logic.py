"""Source-only SQLite arithmetic, NULL, and single-row filter checks."""
import unittest

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.sql_logic import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls

_FILE = "numbers.sql"


def _select(view, start, end):
    ev = view.evaluator
    node = ev.exact_node(_FILE, start, end)
    assert node and not ev.source_error(_FILE), (start, end, ev.source_error(_FILE))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, _FILE, node, view._unit(enclosing(node), "sql")


def _query(source, expr=None):
    start = source.index(expr) if expr is not None else 0
    end = start + len(expr) if expr is not None else len(source)
    return describe(*_select(Inspector({_FILE: source}), start, end))


def _project(expr, tail=""):
    return _query(f"SELECT {expr}{tail};", expr)


class SqlLogicTests(unittest.TestCase):
    def known(self, fact, value, truth="absent"):
        self.assertTrue(fact["complete"], fact)
        self.assertFalse(fact["reasons"])
        self.assertEqual((fact["rowCount"], fact["filterTruth"]), (1, truth))
        self.assertEqual(fact["kind"], "null" if value is None else "integer")
        self.assertIs(type(fact["value"]), type(value))
        self.assertEqual(fact["value"], value)

    def empty(self, fact, truth):
        self.assertTrue(fact["complete"], fact)
        self.assertEqual((fact["rowCount"], fact["kind"], fact["filterTruth"]), (0, "no-row", truth))
        self.assertNotIn("value", fact)

    def unknown(self, fact):
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["reasons"])
        self.assertEqual(fact["kind"], "unknown")
        self.assertFalse({"value", "rowCount", "filterTruth"} & fact.keys())
        self.assertEqual(fact["evidence"], [])

    def test_sql_null_empty_answer_and_static_unknown(self):
        for seed in ("NULL", "-6", "0", "1 + 2", "9 / 0", "CASE WHEN NULL THEN 1 END"):
            tail = f" FROM (SELECT {seed}) WHERE "
            self.known(_project("NULL", tail + "-2"), None, "true")
            self.empty(_project("NULL", tail + "0"), "false")
            self.empty(_project("NULL", tail + "NULL"), "null")
            self.unknown(_project("NULL", tail + "width"))
        self.known(_query("SELECT 4 FROM (SELECT NULL)"), 4)
        self.known(_query("SELECT NULL;"), None)

    def test_nonboolean_operands_and_null_exceptions(self):
        for expr, value in (
            ("FALSE", 0), ("TRUE", 1), ("not null", None), ("not -2", 0),
            ("2 AND -7", 1), ("NULL AND 0", 0), ("0 AND NULL", 0), ("-3 AND NULL", None),
            ("NULL OR 0", None), ("NULL OR 6", 1), ("-3 OR NULL", 1),
            ("NULL = NULL", None), ("NULL <> 1", None), ("NULL >= 0", None),
            ("NULL IS NULL", 1), ("NULL IS NOT NULL", 0), ("NULL IS NOT TRUE", 1),
            ("NULL IS FALSE", 0), ("3 IS TRUE", 1), ("3 = TRUE", 0), ("3 IS 1", 0),
            ("(5 / 0) IS NULL", 1), ("NULL IS NOT 1", 1),
        ):
            with self.subTest(expr=expr):
                self.known(_project(expr), value)

    def test_first_matching_case_branch_and_absent_else(self):
        for expr, value in (
            ("CASE WHEN NULL THEN 5 END", None),
            ("CASE WHEN 1 THEN NULL WHEN 1 THEN 4 ELSE 6 END", None),
            ("CASE WHEN NULL THEN 1 WHEN -2 THEN 3 ELSE 4 END", 3),
            ("CASE WHEN 1 THEN 9 ELSE 2 / 0 END", 9),
            ("CASE 2 WHEN TRUE THEN 8 WHEN 2 THEN 7 ELSE 9 END", 7),
            ("CASE NULL WHEN NULL THEN 3 ELSE 4 END", 4),
            ("CASE 1 WHEN 0 THEN 4 END", None),
            ("CASE WHEN 0 THEN 3 ELSE CASE 0 WHEN FALSE THEN 6 END END", 6),
        ):
            with self.subTest(expr=expr):
                self.known(_project(expr), value)
        for expr in ("CASE WHEN 1 THEN 3 ELSE width END", "CASE WHEN 1 THEN 3 ELSE count(1) END",
                     "CASE WHEN 1 THEN 3 ELSE 4.5 END"):
            self.unknown(_project(expr))

    def test_small_signed_integer_division_and_remainder(self):
        for a in range(-6, 7):
            for b in range(-4, 5):
                # Small magnitudes avoid rounding to the next integer.
                q = int(a / b) if b else None
                r = abs(a) % abs(b) * (-1 if a < 0 else 1) if b else None
                self.known(_project(f"{a} / {b}"), q)
                self.known(_project(f"{a} % {b}"), r)
        for expr in ("NULL * 0", "NULL / 1", "1 % NULL", "1 / (3 - 3)", "-NULL"):
            self.known(_project(expr), None)

    def test_sqlite_precedence_and_token_boundaries(self):
        for expr, value in (("1 + 2 * 3", 7), ("(1 + 2) * 3", 9), ("12 - 4 - 1", 7),
                            ("2 AND NOT 0", 1), ("NOT (0 = 2)", 1), ("(NOT 0) = 2", 0)):
            self.known(_project(expr), value)
        for expr in ("NOT 0 = 2", "0 = 1 < 2"):
            fact = _project(expr)
            self.unknown(fact)
            self.assertIn("precedence", fact["reasons"][0])
        for query in ("SELECT 1AND 0;", "SELECT 2IS TRUE;", "SELECT 1FROM (SELECT 2);",
                      "SELECT\v2;", "SELECT 1 /* gap */ + 4;", "SELECT TRUE ISNULL;"):
            self.unknown(_query(query))

    def test_query_context_and_unsupported_values(self):
        for query in (
            "SELECT 1, 2;", "SELECT 1 AS total;", "SELECT 1 UNION ALL SELECT 2;",
            "SELECT 1 FROM (SELECT 2, 3);", "SELECT 1 FROM (SELECT TRUE AS TRUE) WHERE TRUE;",
            "SELECT 1 FROM (SELECT 2) LIMIT 0;", "SELECT 1 FROM (SELECT 2) ORDER BY 1;",
            "SELECT 1 FROM (SELECT 2) GROUP BY 1;", "SELECT 1 FROM (SELECT 2) WHERE 1.5;",
            "SELECT count(1) FROM (SELECT 3) WHERE FALSE;", "SELECT width FROM (SELECT 3) WHERE FALSE;",
            "SELECT 0 AND missing;", "SELECT 1 IS (TRUE);", "SELECT 1 IN (1, NULL);",
            "SELECT '2' + 1;", "SELECT coalesce(NULL, 2);", "SELECT CAST(3 AS INTEGER);",
        ):
            with self.subTest(query=query):
                self.unknown(_query(query))
        self.unknown(_query("SELECT 1 + 2;", "2"))
        self.unknown(_query("SELECT 1 FROM (SELECT 3) WHERE FALSE;", "3"))
        self.unknown(_query("SELECT 1 FROM (SELECT 3) WHERE FALSE;", "FALSE"))

    def test_boolean_column_name_and_source_whitespace(self):
        self.unknown(_query("SELECT 2 IS TRUE FROM (SELECT true);"))
        self.unknown(_query("SELECT 1 FROM (SELECT FALSE) WHERE 2 IS false;"))
        self.known(_query("SELECT 3 FROM (SELECT TRUE) WHERE NULL IS NULL;"), 3, "true")
        self.known(_query("  SELECT 1;", "1"), 1)
        self.unknown(_query("\vSELECT 1;", "1"))

    def test_evidence_and_whole_statement(self):
        text = "SELECT 7 % 3\nFROM (SELECT -8)\nWHERE NULL OR 1;"
        expr = _query(text, "7 % 3")
        self.known(expr, 1, "true")
        self.assertEqual(expr, _query(text))
        sites = {}
        for row in expr["evidence"]:
            self.assertEqual(set(row), {"role", "file", "line", "byteOffset"})
            self.assertEqual(row["file"], _FILE)
            start, end = (row["byteOffset"][key] for key in ("start", "end"))
            sites[row["role"]] = (row["line"], text[start:end])
        self.assertEqual(sites, dict(statement=(1, text[:-1]), projection=(1, "7 % 3"),
                                     input=(2, "-8"), filter=(3, "NULL OR 1")))

    def test_budget_and_exact_integer_boundaries(self):
        self.known(_project("9007199254740990 + 1"), 9007199254740991)
        for expr in ("9007199254740991 + 1", "9223372036854775807", "-9007199254740992",
                     "100000000 * 100000000", "(" * 25 + "2" + ")" * 25,
                     "CASE " + "WHEN 1 THEN 2 " * 9 + "END"):
            self.unknown(_project(expr))
        self.unknown(_query("SELECT " + " " * 8200 + "1;"))
        self.unknown(_query("SELECT " + " + ".join(["1"] * 180) + ";"))

    def test_snapshot_independence_and_state_compatibility(self):
        text = "SELECT 3 FROM (SELECT 4) WHERE 0;"
        view = Inspector({_FILE: text})
        args = _select(view, 7, 8)
        flow, file, node, unit = args
        original = flow.describe("state", file, node, unit)
        self.assertEqual(original["value"], 3)
        self.empty(describe(*args), "false")
        self.assertEqual(flow.describe("state", file, node, unit), original)
        edited = view.updated({_FILE: text.replace("WHERE 0", "WHERE 1")})
        revised = _select(edited, 7, 8)
        self.known(describe(*revised), 3, "true")
        self.unknown(describe(revised[0], *args[1:]))
        self.empty(describe(*args), "false")

    def test_current_grammar_boundary(self):
        for text in ("SELECT 7 WHERE NULL;", "SELECT 3 WHERE 1=1;", "SELECT 2 == 2;"):
            view = Inspector({_FILE: text})
            self.assertEqual(view.evaluator.source_error(_FILE), "sql parse error")
            self.assertIsNone(view.evaluator.root_of(_FILE))


if __name__ == "__main__":
    unittest.main()
