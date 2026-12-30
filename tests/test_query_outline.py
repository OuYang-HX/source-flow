"""Boundary and locality checks on inert SELECT text."""
from collections import Counter
import json
from types import SimpleNamespace
import unittest

from tree_sitter import Parser

from evaluation.quality import query_outline as exercise
from jstring import Inspector
from jstring.inspection import FACTS
from jstring.languages import grammar
from jstring.query_outline import _Outline, describe
from jstring.query_shape import query_shape


class QueryOutlineTests(unittest.TestCase):
    def setUp(self):
        self.parser = Parser(grammar("sql"))

    def parse(self, source, selected=None):
        root = self.parser.parse(source.encode()).root_node
        start = source.encode().index(selected.encode()) if selected else 0
        end = start + len((selected or source).encode())
        node = root.named_descendant_for_byte_range(start, end)
        return root, node if node.byte_range == (start, end) else None

    def inspect(self, source, selected=None):
        root, node = self.parse(source, selected)
        return describe(None, "Board.sql", node, SimpleNamespace(node=root, lang="sql"))

    def assert_unknown(self, reply):
        self.assertIs(reply["complete"], False)
        self.assertTrue(reply["reasons"])
        self.assertIsNone(reply["counts"])
        self.assertEqual((reply["relations"], reply["joins"], reply["nested"]), ([], [], []))

    def test_scope_and_exact_positions(self):
        sub = "(SELECT f FROM Forms JOIN Shades USING(id))"
        scalar = "(SELECT 3)"
        condition = "(SELECT 9)"
        linked = "LEFT JOIN Paint p ON p.x=" + condition
        text = ("SELECT " + scalar + " AS m FROM " + sub + " AS s " + linked +
                " WHERE EXISTS (SELECT 1 FROM Page WHERE id IN (SELECT id FROM Hidden))")
        source = "-- 画布\n" + text + ";\nSELECT 0;"
        data = self.inspect(source, text)
        self.assertTrue(data["complete"], data)
        self.assertEqual(data["line"], 2)
        self.assertEqual(data["counts"], dict(nested=4, joins=1, relations=2))

        def slices(key):
            spans = (row["byteOffset"] for row in data[key])
            return [source.encode()[p["start"]:p["end"]].decode() for p in spans]

        self.assertEqual(slices("nested"), [scalar, sub, condition, text[text.index("(SELECT 1"):]])
        self.assertEqual(slices("relations"), [sub + " AS s", "Paint p"])
        self.assertEqual(slices("joins"), [linked])
        self.assertEqual(data["joins"][0]["kind"], "left")
        self.assertEqual(data["joins"][0]["condition"], "on")
        self.assertFalse(data["joins"][0]["natural"])
        for fragment in ("SELECT "+scalar+" AS m", scalar, "SELECT 3", "Paint p", text+";"):
            self.assert_unknown(self.inspect(source,fragment))

    def test_malformed_sibling_and_pruned_error(self):
        for source in ("SELECT 1; SELECT x FROM ;", "SELECT (SELECT shade FROM )", "SELECT 1 FROM"):
            root, node = self.parse(source, "SELECT 1" if ";" in source else None)
            self.assertTrue(root.has_error)
            self.assert_unknown(describe(None, "f.sql", node, SimpleNamespace(node=root,lang="sql")))

    def test_unsupported_scopes(self):
        for source in ("WITH t AS (SELECT 7) SELECT * FROM t",
                       "SELECT * FROM a UNION SELECT * FROM b",
                       "SELECT * FROM (SELECT x FROM a UNION SELECT y FROM b) q",
                       "SELECT * FROM p JOIN LATERAL (SELECT 1) x ON TRUE",
                       "SELECT * FROM tally(7) AS t"):
            with self.subTest(source=source):
                self.assert_unknown(self.inspect(source))

    def test_no_identifier_or_literal_payload(self):
        sql = """SELECT 'hiddenSubquery (SELECT 1)' AS tag, "hiddenColumn"
                 FROM "hiddenTitle" AS hiddenAlias /* JOIN hiddenSide */
                 WHERE hiddenValue IN (SELECT 12345678 FROM hiddenTable)"""
        data = self.inspect(sql)
        self.assertTrue(data["complete"],data)
        self.assertEqual(data["counts"], {"relations":1,"joins":0,"nested":1})
        serial = json.dumps(data)
        self.assertNotIn("hidden", serial)
        self.assertNotIn("12345678", serial)

    def test_no_recursion_into_inner_scopes(self):
        # Internal counters verify the actual charged traversal, not just its output.
        measurements = []
        for width in (1, 1600):
            body = ", ".join(str(n) for n in range(width))
            sql = "SELECT * FROM (SELECT " + body + ") AS colors"
            root, stmt = self.parse(sql)
            self.assertFalse(root.has_error)
            visit = _Outline()
            result = visit.collect(stmt)
            self.assertEqual(len(result["nested"]), 1)
            measurements.append((visit.nodes, visit.entries))
            if width > 1:
                self.assertGreater(stmt.descendant_count,4096)
                self.assertFalse(query_shape(stmt)["complete"])
        self.assertEqual(measurements[0],measurements[1])
        self.assertEqual(measurements[0][1],126)

    def test_outer_work_and_depth_caps(self):
        for comments, expected in ((2,True),(3,False)):
            sql = "SELECT " + "/* item */ " * comments + ", ".join(map(str,range(1364)))
            root, _ = self.parse(sql)
            self.assertEqual(root.named_child(0).descendant_count-1,4094+comments)
            answer = self.inspect(sql)
            self.assertEqual(answer["complete"], expected)
            if not expected:
                self.assert_unknown(answer)
                self.assertIn("node limit",answer["reasons"][0])
        for n in (60,61):
            answer=self.inspect("SELECT "+"("*n+"5"+")"*n+" FROM boxes")
            self.assertEqual(answer["complete"],n==60)
            if n==61:
                self.assert_unknown(answer)
                self.assertIn("depth limit",answer["reasons"][0])

    def test_combined_output_and_independent_recursive_cap(self):
        for n in (31,32,100,127,128):
            sql="SELECT "+", ".join("(SELECT 1)" for _ in range(n))+" FROM Sheet"
            view=Inspector({"Sketch.sql":sql})
            span={"start":0,"end":len(sql.encode())}
            old=view.at("Sketch.sql",**span,facts="syntax")["facts"]["syntax"]
            new=exercise._inspect(view,"Sketch.sql",span,"query_outline")["facts"]["query_outline"]
            self.assertEqual(old["complete"],n<=31)
            if n>31:
                self.assertIn("block limit",old["reasons"][0])
            self.assertEqual(new["complete"],n<=127)
            if n<=127:
                self.assertEqual(new["counts"],{"relations":1,"joins":0,"nested":n})
                new["nested"].clear()
                again=exercise._inspect(view,"Sketch.sql",span,"query_outline")
                self.assertEqual(len(again["facts"]["query_outline"]["nested"]),n)
            else:
                self.assert_unknown(new)
            self.assertEqual(old,view.at("Sketch.sql",**span,facts="syntax")["facts"]["syntax"])

    def test_snapshots_and_wrong_scope(self):
        text = "SELECT * FROM Paper"
        view = Inspector({"S.sql":text})
        old = view.evaluator.exact_node("S.sql",0,len(text))
        other = view.updated({"S.sql":text+" CROSS JOIN Note"})
        new = other.evaluator.exact_node("S.sql",0,len(text+" CROSS JOIN Note"))
        self.assert_unknown(describe(None,"S.sql",old,SimpleNamespace(node=new.parent,lang="sql")))
        self.assert_unknown(describe(None,"S.sql",new,SimpleNamespace(node=new.parent,lang="java")))
        self.assert_unknown(describe(None,"S.sql",None,None))
        for chosen, statement, count in ((view,old,0),(other,new,1),(view,old,0)):
            span=dict(start=0,end=statement.end_byte)
            fact=exercise._inspect(chosen,"S.sql",span,"query_outline")["facts"]["query_outline"]
            self.assertEqual(fact["counts"]["joins"],count)
            if "query_outline" in FACTS:
                single=chosen.at("S.sql",**span,facts="syntax,query_outline")
                self.assertEqual(single["facts"]["query_outline"],fact)

    def test_frozen_observations(self):
        questions,labels=exercise.freeze()
        self.assertEqual(exercise.manifest()["count"],104)
        self.assertEqual(Counter(item["guard"] for item in labels),
                         {None:74,"location":11,"unsupported":6,"entries":4,"depth":2,"work":2,"parse":5})
        batch=exercise.observe(questions,"query_outline")
        self.assertEqual(batch["changes"],{})
        self.assertEqual(exercise.score("query_outline",batch["answers"])["counts"],{"exact":74,"guarded":30})


if __name__ == "__main__":
    unittest.main()
