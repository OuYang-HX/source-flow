import json
import unittest

from tree_sitter import Parser

from jstring.languages import grammar
from jstring.query_shape import query_shape


class QueryShapeTests(unittest.TestCase):
    def parse(self, source):
        root = Parser(grammar("sql")).parse(source.encode()).root_node
        self.assertFalse(root.has_error, root)
        return root

    def shapes(self, source):
        result = query_shape(self.parse(source))
        self.assertTrue(result["complete"], result["reasons"])
        self.assertEqual(json.loads(json.dumps(result)), result)
        return result["statements"]

    def test_columns_sources_and_clauses(self):
        source = """-- 今日界面
SELECT DISTINCT p.title AS heading, COUNT(*) AS count, p.*
FROM public.panels AS p LEFT OUTER JOIN labels l ON l.id = p.label_id
WHERE p.visible = TRUE GROUP BY p.title HAVING COUNT(*) > 1
ORDER BY p.title ASC, count DESC NULLS LAST LIMIT 10 OFFSET 2;"""
        query, = self.shapes(source)
        self.assertEqual(query["kind"], "select")
        self.assertTrue(all(query[k] for k in ("distinct", "where", "having", "limit", "offset")))
        title, count, wildcard = query["projections"]
        self.assertEqual((title["qualifier"], title["name"], title["alias"]), ("p", "title", "heading"))
        self.assertEqual(title["line"], 2)
        span = title["byteOffset"]
        self.assertEqual(source.encode()[span["start"]:span["end"]], b"p.title AS heading")
        self.assertEqual((count["kind"], count["name"]), ("invocation", "COUNT"))
        self.assertEqual(wildcard["kind"], "all_fields")
        panel, labels = query["relations"]
        self.assertEqual((panel["schema"], panel["name"], panel["alias"]), ("public", "panels", "p"))
        self.assertEqual(labels["name"], "labels")
        join, = query["joins"]
        self.assertEqual((join["kind"], join["condition"]), ("left", "on"))
        self.assertEqual(query["groupBy"][0]["name"], "title")
        self.assertEqual([t["direction"] for t in query["orderBy"]], ["asc", "desc"])
        self.assertEqual(query["orderBy"][1]["nulls"], "last")

    def test_literal_text_comments_and_quoted_names_stay_local(self):
        source = """SELECT /* hidden_comment */ 'hidden_heading' AS label,
            width AS "hidden_alias", 123456789, TRUE, NULL
            FROM "hidden_relation" WHERE title LIKE '%hidden_pattern%';"""
        query, = self.shapes(source)
        packet = json.dumps(query)
        self.assertNotIn("hidden", packet)
        self.assertNotIn("123456789", packet)
        self.assertEqual(query["projections"][0]["alias"], "label")
        self.assertEqual(len(query["projections"]), 5)
        self.assertEqual(query["relations"][0]["kind"], "object_reference")

    def test_nested_queries_and_selection_scope(self):
        source = """SELECT name FROM panels;
SELECT d.title FROM (SELECT title FROM labels WHERE active) d
    INNER JOIN pages USING(id) CROSS JOIN colors;"""
        outer, page = self.shapes(source)
        self.assertEqual(outer["projections"][0]["name"], "name")
        inner, = page["nested"]
        self.assertTrue(inner["where"])
        self.assertFalse(page["where"])
        self.assertEqual([r.get("name") for r in page["relations"]], [None, "pages", "colors"])
        self.assertEqual([(j["kind"], j["condition"]) for j in page["joins"]],
                         [("inner", "using"), ("cross", None)])
        start = source.index("active")
        node = self.parse(source).named_descendant_for_byte_range(start, start + 6)
        self.assertEqual(query_shape(node)["statements"], [inner])

    def test_cte_union_and_window_remain_separate(self):
        query, = self.shapes("""WITH recent AS (SELECT title FROM labels)
            SELECT title FROM recent UNION ALL SELECT title FROM defaults;""")
        self.assertEqual(query["kind"], "set_operation")
        self.assertEqual(query["nested"][0]["cte"], "recent")
        self.assertEqual(query["operations"], ["union", "all"])
        self.assertEqual([q["relations"][0]["name"] for q in query["branches"]], ["recent", "defaults"])
        query, = self.shapes("""SELECT SUM(width) OVER (PARTITION BY visible ORDER BY label) AS w
            FROM panels ORDER BY width;""")
        self.assertEqual([item["name"] for item in query["orderBy"]], ["width"])

    def test_data_statements_are_syntax_only(self):
        items = self.shapes("""UPDATE panels SET title = 'daily' WHERE id=2;
            DELETE FROM labels WHERE status=0;
            INSERT INTO panels(title) VALUES ('daily');""")
        self.assertEqual([q["kind"] for q in items], ["update", "delete", "insert"])
        self.assertEqual([q["where"] for q in items], [True, True, False])
        self.assertEqual([q["relations"][0]["name"] for q in items], ["panels", "labels", "panels"])
        self.assertNotIn("daily", json.dumps(items))

    def test_unknown_statements_parse_errors_and_budgets(self):
        for source, reason in [
            ("CREATE TABLE labels(id INT);", "unsupported"),
            ("SELECT " + ", ".join(["label"] * 129) + " FROM panels;", "entry limit"),
            ("SELECT title FROM labels;\n" * 33, "block limit"),
            ("SELECT " + "(" * 70 + "1" + ")" * 70 + ";", "depth limit"),
        ]:
            with self.subTest(reason=reason):
                result = query_shape(self.parse(source))
                self.assertFalse(result["complete"])
                self.assertIn(reason, " ".join(result["reasons"]))
        broken = Parser(grammar("sql")).parse(b"SELECT * FROM ;").root_node
        self.assertFalse(query_shape(broken)["complete"])
