"""Independent, inert drawing statements with positional and scope changes."""
import json
from unittest import TestCase

from jstring import Inspector, Request


FILE, FACT = "drawing.sql", "sql_lineage"


def ask(sql, before=""):
    data = (before+sql+";").encode()
    return Inspector({FILE:data}).decide(Request(FILE, len(before.encode()), len(data)-1, FACT)).to_dict()


def view(sql, before=""):
    data = (before+sql).encode()

    def text(point):
        span = point["byteOffset"]
        return data[span["start"]:span["end"]].decode()

    reply = ask(sql, before)
    if reply["reason"] != "solved":
        raise AssertionError(reply)
    fact = reply["answer"]["facts"][FACT]
    return (text(fact["target"]) if fact["target"] else None, fact["explicitTargetColumns"],
            [(text(o["label"]), {(text(p["table"]), text(p["column"])) for p in o["sources"]})
             for o in fact["outputs"]])


class SQLLineage(TestCase):
    def test_direct_source_and_offsets(self):
        sql = "SELECT d.saturation AS shade, d.value, 31 AS code FROM palette d WHERE d.active = 1"
        self.assertEqual(view(sql, "-- 绘图\n"), (None, False, [
            ("shade", {("palette", "saturation")}), ("value", {("palette", "value")}), ("code", set())]))
        answer = json.dumps(ask(sql)["answer"])
        for token in ("saturation", "d.active", "palette", "shade"):
            self.assertNotIn(token, answer)
        self.assertEqual(view("SELECT 3 AS tint"), (None, False, [("tint", set())]))

    def test_aliases_and_explicit_names(self):
        sql = ("WITH a(hue) AS (SELECT red, blue FROM ink), b AS (SELECT hue, blue FROM a) "
               "INSERT INTO page(tint, code) SELECT p.y + p.blue AS leftover, p.y FROM b p(y)")
        self.assertEqual(view(sql), ("page", True, [
            ("tint", {("ink", "red"), ("ink", "blue")}), ("code", {("ink", "red")})]))
        sql = ("INSERT INTO page WITH a AS (SELECT red, blue FROM ink) "
               "SELECT y AS tint FROM (SELECT red, blue FROM a) p(y)")
        self.assertEqual(view(sql), ("page", False, [("tint", {("ink", "red")})]))

    def test_scalar_operands_and_branches(self):
        sql = ("INSERT INTO page SELECT CASE WHEN lid > 0 THEN mix(CAST(red AS INT), blue) "
               "ELSE -yellow END AS shade FROM ink")
        self.assertEqual(view(sql)[2], [("shade", {("ink", s) for s in ("lid", "red", "blue", "yellow")})])
        sql = ("WITH p AS (SELECT red AS x, blue AS y FROM ink UNION ALL SELECT y, x FROM crayon) "
               "SELECT p.x AS hue, p.y + w.y AS tint FROM p LEFT JOIN wash w ON p.x=w.lid")
        self.assertEqual(view(sql)[2], [("hue", {("ink", "red"), ("crayon", "y")}),
                                       ("tint", {("ink", "blue"), ("crayon", "x"), ("wash", "y")})])
        sql = "SELECT x AS y FROM a UNION SELECT b.y FROM b UNION ALL SELECT 7 FROM c"
        self.assertEqual(view(sql)[2], [("y", {("a", "x"), ("b", "y")})])

    def test_ambiguous_or_catalog_dependent(self):
        for sql in ("SELECT x FROM ink i JOIN dye j ON i.id=j.id", "SELECT p.x FROM ink q",
                    "SELECT * FROM ink", "SELECT i.* FROM ink i", "SELECT light + dark FROM ink",
                    "SELECT ink FROM ink", "SELECT x FROM ink AS p(x)", "SELECT v FROM (SELECT x FROM t) p",
                    "SELECT x FROM a UNION SELECT x,y FROM b", "SELECT x FROM a EXCEPT SELECT y FROM b",
                    'SELECT "color" AS hue FROM ink', "SELECT x FROM a p,b p",
                    "INSERT INTO page(x) SELECT x,y FROM ink", "INSERT INTO page(x,x) SELECT x,y FROM ink",
                    "SELECT (SELECT x FROM b) AS tint FROM a", "SELECT a.x FROM a NATURAL JOIN b"):
            with self.subTest(sql=sql):
                self.assertEqual(ask(sql)["reason"], "unsupported")

    def test_only_selected_statement(self):
        inner = "SELECT red AS tint FROM ink"
        self.assertEqual(ask(inner, "SELECT 1; ")["reason"], "solved")
        self.assertEqual(ask(inner, "INSERT INTO page ")["reason"], "invalid_input")  # Two sibling nodes.
        for body, before, after in ((inner, "WITH a AS (", ") SELECT tint FROM a;"),
                                    ("red", "SELECT ", " AS tint FROM ink;")):
            inspector = Inspector({FILE: before + body + after})
            req = Request(FILE, len(before), len(before+body), FACT)
            self.assertEqual(inspector.decide(req).to_dict()["reason"], "unsupported")

    def test_only_expand_known_headings(self):
        sql = ("WITH p AS (SELECT red AS tone, blue FROM ink) "
               "SELECT t.*, 0 AS light FROM (SELECT p.* FROM p) t(color)")
        self.assertEqual(view(sql)[2], [("color", {("ink", "red")}), ("blue", {("ink", "blue")}),
                                       ("light", set())])
        sql = "WITH p AS (SELECT a.* FROM studio.ink a) SELECT p.red AS hue FROM p"
        self.assertEqual(view(sql)[2], [("hue", {("studio.ink", "red")})])
        self.assertEqual(view("SELECT red FROM (SELECT * FROM ink)")[2], [("red", {("ink", "red")})])
        for sql in ("WITH p AS (SELECT * FROM ink) SELECT * FROM p",
                    "WITH p AS (SELECT * FROM ink) SELECT red FROM p c(red)",
                    "SELECT x FROM (SELECT i.*, 0 AS x FROM ink i) d",
                    "SELECT missing.* FROM (SELECT red FROM ink) p"):
            self.assertEqual(ask(sql)["reason"], "unsupported")

    def test_namespace_and_set_arms(self):
        sql = "INSERT INTO art.sheet SELECT DISTINCT studio.ink.red FROM studio.ink"
        self.assertEqual(view(sql), ("art.sheet", False, [("red", {("studio.ink", "red")})]))
        sql = "INSERT INTO page (SELECT red FROM t) UNION ALL (SELECT y FROM dye)"
        self.assertEqual(view(sql)[2], [("red", {("t", "red"), ("dye", "y")})])
        for sql in ("SELECT studio.ink.red FROM studio.ink i", "SELECT a.ink.red FROM b.ink",
                    "SELECT ink.red FROM a.ink, b.ink", "SELECT a.ink.red FROM a.ink ink"):
            self.assertEqual(ask(sql)["reason"], "unsupported")

    def test_scalar_scope_and_deferred_resolution(self):
        sql = ("SELECT MAX(t.x), (SELECT t.y) AS shade, "
               "(SELECT SUM(p.w) FROM paper p WHERE p.z=t.y) AS total FROM ink t")
        self.assertEqual(view(sql)[2], [("MAX", {("ink", "x")}), ("shade", {("ink", "y")}),
                                       ("total", {("paper", "w")})])
        sql = ("WITH s AS (SELECT (SELECT MIN(p.h) FROM paper p) AS code FROM ink), "
               "paper AS (SELECT x AS h FROM canvas) SELECT code FROM s")
        self.assertEqual(view(sql)[2], [("code", {("paper", "h")})])
        for query in ("SELECT MAX(w) FROM paper", "SELECT x,y", "SELECT MAX(i.w) FROM paper i GROUP BY i.code",
                      "SELECT MAX(t.x) FROM paper p"):
            sql = "SELECT (" + query + ") AS total FROM ink t"
            self.assertEqual(ask(sql)["reason"], "unsupported")

    def test_work_limit(self):
        branches = " UNION ALL ".join("SELECT x FROM ink" for _ in range(9))
        self.assertEqual(ask(branches)["reason"], "exhausted")
