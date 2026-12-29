"""Single-row projection lineage. Fixtures are parsed as text only."""
import unittest

from jstring import Evaluator, Inspector
from jstring.sql_state import describe


def selected(query):
    prefix, tail = query.split("«")
    target, suffix = tail.split("»")
    src = prefix + target + suffix
    inspector = Inspector({"layout.sql": src})
    start = len(prefix.encode())
    end = start + len(target.encode())
    assert inspector.evaluator.exact_node("layout.sql", start, end), query
    return inspector.at("layout.sql", start, end, facts="state,constraints")["facts"]


class SqlStateTests(unittest.TestCase):
    def test_cte_arithmetic_and_source_positions(self):
        query = ("WITH box AS (SELECT 4 AS width, 2 AS gap)\n"
                 "SELECT «b.width + b.gap * 2» AS total FROM box AS b;")
        facts = selected(query)
        state = facts["state"]
        self.assertTrue(state["complete"], state)
        self.assertEqual(state["value"], 8)
        self.assertEqual(facts["constraints"]["interval"], {"lower": 8, "upper": 8})
        self.assertEqual([(e["role"], e["line"]) for e in state["evidence"]],
                         [("sql-column", 1)] * 2 + [("sql-reference", 2)] * 2)
        for step in state["evidence"]:
            self.assertEqual(set(step), {"file", "line", "byteOffset", "role"})
            self.assertEqual(step["file"], "layout.sql")

    def test_explicit_column_lists_earlier_ctes_and_derived_tables(self):
        for query, expected in [
            ("WITH box(width,gap) AS (SELECT 3,1), panel AS (SELECT width*2 AS size FROM box) "
             "SELECT «size» FROM panel;", 6),
            ("SELECT «(f.width + 1)*2» FROM (SELECT 3 AS width) f;", 8),
            ("SELECT «width» FROM (SELECT -2 AS width) AS panel;", -2),
            ("SELECT «width» FROM (SELECT 3 AS width);", 3),
            ("WITH box AS (SELECT 6 AS width) SELECT «panel.width-2» FROM "
             "(SELECT box.width AS width FROM box) panel;", 4),
            ("WITH box AS (SELECT 5 AS Width) SELECT «WIDTH» FROM box;", 5),
            ("SELECT «f.visible» FROM (SELECT TRUE AS visible) AS f;", True),
            ("SELECT «f.caption» FROM (SELECT 'compact' AS caption) AS f;", "compact"),
            ("SELECT «f.gap» FROM (SELECT NULL AS gap) AS f;", None),
        ]:
            with self.subTest(query=query):
                fact = selected(query)["state"]
                self.assertTrue(fact["complete"], fact)
                self.assertIs(type(fact["value"]), type(expected))
                self.assertEqual(fact["value"], expected)

    def test_no_catalog_filters_ambiguity_or_dialect_conversions(self):
        for query in [
            "SELECT «width» FROM layout;",
            "SELECT «width» FROM (SELECT 3 AS width FROM tiles) f;",
            "SELECT «width» FROM (SELECT 3 AS width) f WHERE 1=0;",
            "SELECT «width» FROM (SELECT 3 AS width) f ORDER BY width;",
            "SELECT «width» FROM (SELECT 3 AS width) f LIMIT 1;",
            "SELECT «width» FROM (SELECT 3 AS width) f, tiles;",
            "SELECT «width» FROM (SELECT 3 AS width) f JOIN tiles ON true;",
            "SELECT «width» FROM (SELECT 3 AS width, 2 AS Width) f;",
            "SELECT «width»,width FROM (SELECT 3 AS width) f;",
            "SELECT «width» FROM (SELECT 3 AS width, * FROM tiles) f;",
            "SELECT «width» FROM (SELECT 3 AS width, 2) f;",
            'SELECT «width» FROM (SELECT 3 AS "width") f;',
            "SELECT «other.width» FROM (SELECT 3 AS width) f;",
            "SELECT «width» FROM (SELECT 3 AS width UNION ALL SELECT 2) f;",
            "SELECT «width» FROM (SELECT 3 AS width) f UNION ALL SELECT 2;",
            "SELECT «width» FROM (SELECT CAST(3 AS INT) AS width) f;",
            "SELECT CAST(«width» AS INT) FROM (SELECT 3 AS width) f;",
            "SELECT «width/2» FROM (SELECT 4 AS width) f;",
            "SELECT «width+1» FROM (SELECT 2147483647 AS width) f;",
            "SELECT «width+1» FROM (SELECT TRUE AS width) f;",
            "SELECT «width+1» FROM (SELECT '3' AS width) f;",
            "WITH RECURSIVE box AS (SELECT 1 AS width) SELECT «width» FROM box;",
            "WITH box AS (SELECT width AS width FROM box) SELECT «width» FROM box;",
            "WITH box AS (SELECT 1 AS width) SELECT «width» FROM ui.box;",
            "WITH box AS (SELECT 1 AS width) SELECT «box.width» FROM box f;",
            "WITH box AS (SELECT 1 AS width), box AS (SELECT 2 AS width) SELECT «width» FROM box;",
            "WITH box(width,width) AS (SELECT 1,2) SELECT «width» FROM box;",
            "WITH box(width,gap) AS (SELECT 1) SELECT «width» FROM box;",
            "WITH box AS (SELECT w AS width FROM grid), grid AS (SELECT 3 AS w) SELECT «width» FROM box;",
        ]:
            with self.subTest(query=query):
                fact = selected(query)["state"]
                self.assertFalse(fact["complete"], fact)
                self.assertNotIn("value", fact)

    def test_statement_and_snapshot_boundaries(self):
        query = "WITH box AS (SELECT 4 AS width) SELECT width FROM box; SELECT width FROM box;"
        file = "layout.sql"
        ev = Evaluator({file: query})
        root = ev.root_of(file)
        a, b = query.index("width FROM"), query.rindex("width FROM")
        first, second = (ev.exact_node(file, k, k + 5) for k in (a, b))
        self.assertIsNone(describe(file, second, root))
        self.assertEqual(describe(file, first, root).values, (4,))
        updated = ev.updated({file: query.replace("4 AS", "8 AS")})
        self.assertIsNone(describe(file, first, updated.root_of(file)))
        self.assertEqual(describe(file, updated.exact_node(file, a, a + 5), updated.root_of(file)).values, (8,))

    def test_filter_input_is_known_before_filtering_a_closed_row(self):
        for query, expected, columns in [
            ("SELECT 1 FROM (SELECT FALSE AS flag) AS s WHERE «flag»;", False, 1),
            ("SELECT 1 FROM (SELECT TRUE AS flag) AS s WHERE ((«s.flag»));", True, 1),
            ("SELECT 1 FROM (SELECT FALSE AS flag) AS s WHERE s.«FLAG»;", False, 1),
            ("WITH seed AS (SELECT TRUE AS flag) SELECT 1 FROM seed WHERE «flag»;", True, 1),
            ("SELECT 1 FROM (SELECT t.enabled AS flag FROM (SELECT TRUE AS enabled) t) s "
             "WHERE «flag»;", True, 2),
            ("SELECT 1 FROM (SELECT FALSE AS flag FROM (SELECT TRUE AS flag) t) s "
             "WHERE «flag»;", False, 1),
        ]:
            with self.subTest(query=query):
                state = selected(query)["state"]
                self.assertTrue(state["complete"], state)
                self.assertIs(state["value"], expected)
                roles = [step["role"] for step in state["evidence"]]
                self.assertEqual(roles.count("sql-column"), columns)
                self.assertIn("sql-reference", roles)

    def test_input_does_not_prove_cardinality_or_names_beyond_the_closed_row(self):
        for query in [
            "SELECT «flag» FROM (SELECT FALSE AS flag) AS s WHERE flag;",
            "SELECT «flag» FROM (SELECT TRUE AS flag) AS s WHERE flag;",
            "SELECT 1 FROM (SELECT 1 AS flag) s WHERE «flag»;",
            "SELECT 1 FROM (SELECT NULL AS flag) s WHERE «flag»;",
            "SELECT 1 FROM (SELECT $1 AS flag) s WHERE «flag»;",
            "SELECT 1 FROM (SELECT TRUE AS flag) s WHERE NOT «flag»;",
            "SELECT 1 FROM (SELECT TRUE AS flag) s WHERE «flag» AND FALSE;",
            "SELECT 1 FROM (SELECT TRUE AS flag) s WHERE «other.flag»;",
            "SELECT 1 FROM (SELECT TRUE AS flag) s WHERE «flag» LIMIT 1;",
            "SELECT 1 FROM (SELECT TRUE AS flag) s WHERE «flag» ORDER BY 1;",
            "SELECT 1 FROM (SELECT TRUE AS flag) s, t WHERE «flag»;",
            "SELECT 1 FROM items WHERE «flag»;",
            "SELECT TRUE AS flag FROM (SELECT FALSE AS flag) s WHERE «flag»;",
            "SELECT 1 FROM (SELECT FALSE AS flag, TRUE AS Flag) s WHERE «flag»;",
            "SELECT 1 FROM (SELECT TRUE AS flag FROM (SELECT FALSE AS TRUE) s) t WHERE «flag»;",
            "SELECT 1 FROM (SELECT FALSE AS flag FROM (SELECT TRUE AS False) s) t WHERE «flag»;",
            "SELECT 1 FROM (SELECT flag AS keep FROM (SELECT FALSE AS flag) s WHERE flag) t WHERE «keep»;",
        ]:
            with self.subTest(query=query):
                state = selected(query)["state"]
                self.assertFalse(state["complete"], state)
                self.assertNotIn("value", state)

    def test_small_bounds_and_existing_scalar_fallback(self):
        wide = ", ".join(f"{i} AS w{i}" for i in range(17))
        self.assertFalse(selected(f"SELECT «w0» FROM (SELECT {wide}) f;")["state"]["complete"])
        nested = "SELECT 3 AS width"
        for _ in range(9):
            nested = f"SELECT width AS width FROM ({nested}) f"
        self.assertFalse(selected(f"SELECT «width» FROM ({nested}) f;")["state"]["complete"])
        self.assertEqual(selected("SELECT «2+3» AS width;")["state"]["value"], 5)
