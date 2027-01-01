from unittest import TestCase

from tests.test_sql_lineage import ask, view


def inputs(sql):
    data = sql.encode()

    def text(pt):
        off = pt["byteOffset"]
        return data[off["start"]:off["end"]].decode()

    result = ask(sql)
    if result["reason"] != "solved":
        raise AssertionError(result)
    return {text(o["label"]): [(text(m["site"]), [text(p) for p in m["tables"]]) for m in o.get("rowSets", [])]
            for o in result["answer"]["facts"]["sql_lineage"]["outputs"]}


class ExplicitRows(TestCase):
    def test_fields_are_separate_from_rows(self):
        sql = "SELECT 1 AS c, COUNT(*) FILTER (WHERE ink > 0) AS n, COUNT(ink) AS k FROM tones"
        self.assertEqual(inputs(sql), {"n": [("*", ["tones"])], "c": [], "k": []})
        self.assertEqual(view(sql)[2], [("c", set()), ("n", {("tones", "ink")}), ("k", {("tones", "ink")})])

    def test_row_scope_is_not_a_projected_column(self):
        sql = ("WITH p AS (SELECT a.x FROM canvas a JOIN colors b ON a.n=b.n), "
               "q AS (SELECT x FROM p UNION ALL SELECT ink FROM old_sheet) "
               "SELECT COUNT(*) OVER (ORDER BY x) AS r FROM q")
        self.assertEqual(inputs(sql), {"r": [("*", ["canvas", "colors", "old_sheet"])]})
        self.assertEqual(view(sql)[2], [("r", {("canvas", "x"), ("old_sheet", "ink")})])
        sql = "SELECT count(*) AS n FROM (SELECT a.* FROM paint a JOIN dye b ON a.id=b.id) c"
        self.assertEqual(inputs(sql), {"n": [("*", ["paint", "dye"])]})

    def test_propagation_and_local_scalar_scope(self):
        sql = ("WITH t AS (SELECT COUNT(*) AS n FROM studio.art) "
               "SELECT p.n + p.n AS repeated, (SELECT COUNT(*) FROM pages) AS independent, "
               "(SELECT COUNT(*)) AS scalar, COUNT(*) OVER () AS grouped FROM t p")
        self.assertEqual(inputs(sql), {"repeated": [("*", ["studio.art"])],
                                       "independent": [("*", ["pages"])], "scalar": [("*", [])],
                                       "grouped": [("*", ["studio.art"])]})

    def test_never_expand_a_physical_star(self):
        for sql in ("SELECT * FROM palette", "SELECT shade(*) AS n FROM ink",
                    "SELECT COUNT(t.*) AS n FROM palette t", "SELECT * FROM (SELECT * FROM t) a"):
            self.assertNotEqual(ask(sql)["reason"], "solved")
