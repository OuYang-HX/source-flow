"""No database or execution. A parse adapter must round-trip every original byte range."""
import unittest

from jstring import Inspector


def locate(text, part):
    raw = part.encode()
    start = text.encode().rindex(raw)
    return start, start+len(raw)


def select(text, part):
    return Inspector({"a.sql": text}).at("a.sql", *locate(text, part), facts="sql_projection")


class FragmentTests(unittest.TestCase):
    def test_statement_boundaries_ordinary_positions_and_no_repair_of_other_facts(self):
        src = ("-- 绘图\r\nSELECT 'FROM x' AS label ORDER BY label;\r\n"
               "SELECT 8 AS \"宽 度\", /* ORDER BY */ 9 AS height\r\n"
               "GROUP BY 2, 1 ORDER BY \"宽 度\" NULLS FIRST, height DESC NULLS LAST;")
        view = Inspector({"a.sql": src})
        self.assertEqual(view.evaluator.source_error("a.sql"), "sql parse error")
        self.assertIsNone(view.evaluator.root_of("a.sql"))
        for name, term, number, line in (("label", "'FROM x' AS label", 1, 2),
                                         ('"宽 度"', '8 AS "宽 度"', 1, 3),
                                         ("height", "9 AS height", 2, 3),
                                         ("2", "9 AS height", 2, 3)):
            with self.subTest(name=name):
                left, right = locate(src, name)
                row = view.at("a.sql", left, right, facts="syntax,sql_projection,value")
                self.assertFalse(row["facts"]["value"]["complete"])
                self.assertFalse(row["facts"]["syntax"]["complete"])
                self.assertEqual(row["byteOffset"], {"start": left, "end": right})
                fact = row["facts"]["sql_projection"]
                self.assertTrue(fact["complete"], fact)
                self.assertEqual(fact["ordinal"], number)
                self.assertTrue(fact["assumptions"])
                self.assertEqual(fact["projection"]["line"], line)
                start, end = locate(src, term)
                self.assertEqual(fact["projection"]["byteOffset"], {"start": start, "end": end})
        self.assertIsNone(view.evaluator.exact_node("a.sql", *locate(src, "height")))
        self.assertNotIn("byteOffset", view.at("a.sql", *locate(src, "height"), facts="syntax"))

    def test_quoted_identity_ignores_strings_and_comments(self):
        for name, other in (('"Wide""Label"', '"Wide~~Label"'), ('"色""度"', '"色度"'),
                            ('"C""""D"', '"C""D"'), ('"n""s"', '"N""s"')):
            text = f"""-- "" ORDER BY
SELECT 'it''s "" valid' AS {name}, 4 AS {other}
ORDER BY {name} NULLS LAST;"""
            with self.subTest(name=name):
                result = select(text, name)["facts"]["sql_projection"]
                self.assertTrue(result["complete"], result)
                self.assertEqual(result["ordinal"], 1)
                span = result["projection"]["byteOffset"]
                self.assertEqual(text.encode()[span["start"]:span["end"]].decode(),
                                 f"""'it''s "" valid' AS {name}""")

    def test_isolated_sibling_blocks_and_no_synthetic_table(self):
        sql = "SELECT 1 AS x ORDER BY 1; SELECT 4 AS x FROM p ORDER BY x NULLS FIRST;"
        row = select(sql, "x")["facts"]["sql_projection"]
        self.assertEqual(row["projection"]["byteOffset"]["start"], sql.index("4"))
        for source, item in (("SELECT w AS x ORDER BY x;", "x"),
                             ("SELECT * ORDER BY 1;", "1"),
                             ("SELECT 2 AS x, 3 AS x ORDER BY x;", "x"),
                             ("SELECT 2 AS x ORDER BY y;", "y"),
                             ("SELECT 1 AS marker ORDER BY _sf_input_;", "_sf_input_"),
                             ("SELECT 1 AS x FROM p GROUP BY x ORDER BY x NULLS FIRST;", "x ORDER"),
                             ("SELECT 1 AS x ORDER BY x; SELECT (;", "x"),
                             ("SELECT 'x' AS yORDER BY y;", "y"),
                             ("SELECT 1 AS x ORDER BY x NULLS MIDDLE;", "x"),
                             ("SELECT $$$$ AS x ORDER BY x;", "x"),
                             ("SELECT 1 AS x ORDER BY x; "*17, "x")):
            with self.subTest(source=source[:70]):
                fact = select(source, item)["facts"]["sql_projection"]
                self.assertFalse(fact["complete"], fact)
                self.assertTrue(fact["reasons"])
                self.assertIsNone(fact.get("projection"))

    def test_batch_bounds_updates_and_mutation(self):
        sql = "SELECT 6 AS size ORDER BY size;"
        view = Inspector({"a.sql": sql})
        span = locate(sql, "size")
        requests = [span, span, (span[0]+1, span[1]), (True, 2), ([], None)]
        rows = view.at_many("a.sql", requests, facts="sql_projection")
        first = rows[0]["facts"]["sql_projection"]
        self.assertTrue(first["complete"])
        first["projection"]["byteOffset"].clear()
        self.assertTrue(rows[1]["facts"]["sql_projection"]["projection"]["byteOffset"])
        for row in rows[2:]:
            self.assertNotIn("byteOffset", row)
        changed = view.updated({"a.sql": sql.replace("6 AS size", "7 AS area")})
        self.assertFalse(changed.at("a.sql", *span, facts="sql_projection")["facts"]["sql_projection"]["complete"])
        self.assertEqual(view.at("a.sql", *span, facts="sql_projection"), rows[1])
        with self.assertRaisesRegex(ValueError, "limit"):
            view.at_many("a.sql", [span]*2049, facts="sql_projection")
        many = {str(n)+".sql": sql for n in range(24)}
        a = Inspector(many)
        b = Inspector(dict(reversed(many.items())))
        self.assertEqual(len(a.evaluator._sql_fragments), 16)
        self.assertEqual(a.evaluator._sql_fragments, b.evaluator._sql_fragments)
        for f in many:
            self.assertEqual(a.at(f, *span, facts="sql_projection"), b.at(f, *span, facts="sql_projection"))
