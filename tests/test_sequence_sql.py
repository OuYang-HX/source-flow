"""Parse inert palette examples with Tree-sitter only."""

import unittest

import tree_sitter_sql
from tree_sitter import Language, Parser

from jstring.decision_errors import Unsupported
from jstring.sequence_sql import parse


def _document(source):
    return Parser(Language(tree_sitter_sql.language())).parse(source).root_node


def _selects(node):
    if node.type == "select":
        yield node
    for child in node.named_children:
        yield from _selects(child)


class PaletteRowTests(unittest.TestCase):
    def test_literal_ranges(self):
        root = _document(b"SELECT 1, 22, 3;")
        target, = _selects(root)
        self.assertEqual((target.start_byte, target.end_byte), (0, 15))
        values = parse(target)
        self.assertIsInstance(values, tuple)
        self.assertEqual([(v.type, v.text, v.start_byte, v.end_byte) for v in values],
                         [("literal", b"1", 7, 8), ("literal", b"22", 10, 12),
                          ("literal", b"3", 14, 15)])
        for other in (root, target.parent, target.children[1], *values):
            with self.assertRaises(Unsupported):
                parse(other)

    def test_spacing(self):
        for source in (b"select 0", b"  SeLeCt\n0  ;\n"):
            target, = _selects(_document(source))
            self.assertEqual(tuple(v.text for v in parse(target)), (b"0",))

    def test_rejected_shapes(self):
        for source in (
            b"SELECT 1 FROM palette;", b"SELECT 1 AS red;", b"SELECT 1 red;",
            b"SELECT 1 + 2;", b"SELECT (1);", b"SELECT (SELECT 1);",
            b"SELECT 1 UNION SELECT 2;", b"SELECT DISTINCT 1;",
            b"SELECT 1 ORDER BY 1;", b"SELECT 1 LIMIT 1;", b"SELECT 1; SELECT 2;",
            b"SELECT /* red */ 1;", b"-- blue\nSELECT 1;", b"SELECT 1; -- red",
            b"SELECT 1, -2;", b"SELECT '1';", b"SELECT 1.0;", b"SELECT 1e2;",
            b"SELECT red;", b"SELECT 1,",
        ):
            with self.subTest(source=source):
                targets = list(_selects(_document(source)))
                self.assertTrue(targets)
                for target in targets:
                    with self.assertRaises(Unsupported):
                        parse(target)
