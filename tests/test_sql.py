import unittest

import tree_sitter_sql
from tree_sitter import Language, Parser

from jstring.sql import evaluate


def sql(expr):
    src = ("SELECT " + expr + " AS title FROM items;").encode()
    root = Parser(Language(tree_sitter_sql.language())).parse(src).root_node
    assert not root.has_error, root
    target = root.named_descendant_for_byte_range(7, 7 + len(expr.encode()))
    assert target.text == expr.encode()
    return evaluate(root, [target], "sql")[target]


class SqlTests(unittest.TestCase):
    def test_single_quoted(self):
        self.assertEqual(sql("'It''s' || ('中文' || '!')").values, ("It's中文!",))
        self.assertEqual(sql(r"'test\n' || ''").values, ("test\\n",))
        self.assertEqual(sql("'a' /* ignore */ || 'b'").values, ("ab",))
        self.assertEqual(sql("''''").values, ("'",))
        self.assertEqual(sql("'alias' 'here'").kind, "unknown")

    def test_cases(self):
        self.assertEqual(sql("CASE WHEN flag THEN 'A' ELSE 'A' END").values, ("A",))
        expr = "'[' || CASE n WHEN 0 THEN '红' WHEN 1 THEN '黄' ELSE '绿' END || ']'"
        self.assertEqual(sql(expr).values, ("[红]", "[黄]", "[绿]"))
        self.assertEqual(sql("CASE WHEN flag THEN 'yes' END").kind, "unknown")
        self.assertEqual(sql("CASE WHEN flag THEN 'yes' ELSE title END").kind, "unknown")

    def test_non_literals(self):
        for expr in ["title", "'Hello' || title", "1", "NULL", '"identifier"', "? || 'x'",
                     "lower('X')", "'a' + 'b'"]:
            with self.subTest(expr=expr):
                self.assertEqual(sql(expr).kind, "unknown")

    def test_limits(self):
        arms = " ".join(f"WHEN {i} THEN '{i}'" for i in range(8))
        self.assertEqual(sql("CASE n " + arms + " ELSE 'Other' END").kind, "unknown")
        self.assertEqual(sql(" || ".join(["'x'"] * 50)).kind, "unknown")

    def test_select_list_only(self):
        source = b"SELECT 'show' FROM tabs WHERE name = 'hide';"
        root = Parser(Language(tree_sitter_sql.language())).parse(source).root_node
        names = [b"'show'", b"'hide'"]
        nodes = [root.named_descendant_for_byte_range(source.index(n), source.index(n) + len(n))
                 for n in names]
        values = evaluate(root, nodes, "sql")
        self.assertEqual(values[nodes[0]].values, ("show",))
        self.assertEqual(values[nodes[1]].kind, "unknown")
