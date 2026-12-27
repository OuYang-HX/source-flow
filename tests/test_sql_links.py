import unittest

from jstring import Evaluator


def value(query):
    before, rest = query.split("«")
    expr, after = rest.split("»")
    data = (before + expr + after).encode()
    start = len(before.encode())
    return Evaluator({"tabs.sql": data}).at("tabs.sql", start, start + len(expr.encode()), text=expr)


class SqlLinksTests(unittest.TestCase):
    def test_cte_aliases_and_explicit_column_names(self):
        v = value("""WITH first(a,b) AS (SELECT '今日','简报'),
                     second AS (SELECT a || b AS caption FROM first)
                     SELECT «'【' || s.caption || '】'» FROM second AS s;""")
        self.assertEqual(v.values, ("【今日简报】",))
        self.assertEqual(value("""WITH titles AS (SELECT 'x' AS "Caption")
                                   SELECT «CAPTION» FROM titles""").values, ("x",))

    def test_derived_table_and_set_projection(self):
        v = value("""SELECT «u.t || '!'» FROM
                      (SELECT 'A' AS t UNION ALL SELECT 'B' UNION ALL SELECT 'B') u""")
        self.assertEqual(v.values, ("A!", "B!"))
        self.assertEqual(value("""WITH labels(t) AS
                                (SELECT 'a' UNION ALL SELECT name FROM settings)
                                SELECT «t» FROM labels""").kind, "unknown")

    def test_scoped_values_do_not_cross_statements(self):
        src = "WITH labels AS (SELECT 'A' AS t) SELECT t FROM labels; SELECT t FROM labels;"
        e = Evaluator({"a.sql": src})
        first = src.index("t FROM")
        second = src.rindex("t FROM")
        self.assertEqual([v.values for v in e.at_many(
            "a.sql", [(second, second + 1, "t"), (first, first + 1, "t")])], [(), ("A",)])

    def test_projection_keeps_union_rows_and_shared_prefixes(self):
        rows = "SELECT 'a','1' UNION ALL SELECT 'b','2' UNION ALL SELECT 'a','3'"
        expr = "concat(x, '-', y, x)"
        stmt = (f"WITH labels(a,b) AS ({rows}), items(x,y) AS (SELECT a,b FROM labels) "
                f"SELECT {expr} FROM items")
        for explain in (False, True):
            ev = Evaluator({"labels.sql": stmt}, explain=explain)
            # Fill the per-column cache in reverse order before evaluating.
            for column in ("y", "x"):
                pos = stmt.rindex(column)
                self.assertIsNone(ev.at("labels.sql", pos, pos + 1).reason)
            start = stmt.index(expr)
            v = ev.at("labels.sql", start, start + len(expr))
            self.assertEqual(v.values, ("a-1a", "b-2b", "a-3a"))

    def test_two_unrelated_case_expressions_still_combine(self):
        result = value("SELECT «(CASE WHEN u THEN 'a' ELSE 'b' END) || "
                       "(CASE WHEN v THEN '1' ELSE '2' END)» FROM flags")
        self.assertEqual(set(result.values), {"a1", "a2", "b1", "b2"})

    def test_ambiguous_or_recursive_relations(self):
        for src in [
            "WITH l AS (SELECT 'A' AS t) SELECT «t» FROM l, other",
            "WITH l AS (SELECT 'A' AS t) SELECT «l.t» FROM other LEFT JOIN l ON true",
            "WITH l AS (SELECT 'A' AS t) SELECT «t» FROM main.l",
            "WITH l AS (SELECT 'A' AS t) SELECT «wrong.t» FROM l AS q",
            "WITH l AS (SELECT 'A' AS t, 'B' AS t) SELECT «t» FROM l",
            "WITH l AS (SELECT 'A' AS t, * FROM base) SELECT «t» FROM l",
            "WITH l AS (SELECT t FROM l) SELECT «t» FROM l",
            "WITH l AS (SELECT 'A' AS t) SELECT «t» FROM (SELECT t FROM other) s",
        ]:
            with self.subTest(src=src):
                result = value(src)
                self.assertEqual(result.kind, "unknown")
                self.assertNotIn("parse error", result.reason)

    def test_null_and_string_functions(self):
        for expr, expected in [
            ("ifnull(NULL, '备用')", ("备用",)),
            ("coalesce(null, 'A', name)", ("A",)),
            ("concat('A', NULL, 'B')", ("AB",)),
            ("coalesce(name, 'B')", ()), ("concat('A', name)", ()),
            ("coalesce(NULL, NULL)", ()), ("ifnull(NULL, NULL)", ()),
        ]:
            with self.subTest(expr=expr):
                self.assertEqual(value(f"SELECT «{expr}» FROM config").values, expected)
