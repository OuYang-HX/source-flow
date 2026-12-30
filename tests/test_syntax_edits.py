"""Single-splice coordinates and snapshot isolation, using inert Java text."""
import unittest
from unittest.mock import Mock

from tree_sitter import Parser

from jstring.engine import _line_data
from jstring.languages import grammar
from jstring.syntax_edits import reparse


def _render(member):
    return _line_data(("// header\r\n" * 110 + "class C {\r" + member + "\r\n}\n").encode(), "java")


def _shape(node):
    return (node.type, node.range, node.is_missing, [_shape(c) for c in node.children])


class SyntaxEdits(unittest.TestCase):
    def test_coordinates(self):
        prefix = "// 中文\r\nα".encode()
        tail = b"z" * 40000
        for before, after in [("一", "乀"), ("", "β\r\nx"), ("β\r\nx", ""), ("\r", "")]:
            with self.subTest(before=before, after=after):
                old = prefix + before.encode() + tail
                new = prefix + after.encode() + tail
                tree, parser = Mock(), Mock()
                tree.root_node.has_error = False
                reparse(parser, tree, old, new)

                def point(s):
                    lines = ("α" + s).split("\n")
                    return len(lines), len(lines[-1].encode())

                tree.copy.return_value.edit.assert_called_once_with(
                    len(prefix), len(old) - len(tail), len(new) - len(tail),
                    (1, 2), point(before), point(after))
                tree.edit.assert_not_called()
                parser.parse.assert_called_once_with(new, tree.copy.return_value)

    def test_versions(self):
        parser = Parser(grammar("java"))
        old = _render('String 名 = "一";')
        base = parser.parse(old)
        original = base.root_node
        versions = [(old, base)]
        for parent, member in [(0, 'String 名 = "乀";'), (1, 'int a;\r// x\rint b;'),
                               (2, 'int a;'), (0, 'String 名 = "😀";'), (3, 'int = ;')]:
            data = _render(member)
            updated = reparse(parser, versions[parent][1], versions[parent][0], data)
            self.assertIsNotNone(updated)
            versions.append((data, updated))
        self.assertTrue(versions[-1][1].root_node.has_error)
        self.assertIsNone(reparse(parser, versions[-1][1], versions[-1][0], old))
        self.assertEqual(original.text, old)
        for data, tree in versions:
            self.assertEqual(tree.root_node.text, data)
            self.assertEqual(_shape(tree.root_node), _shape(parser.parse(data).root_node))
        equivalent = _line_data(old.replace(b"{\n", b"{\r"), "java")
        self.assertEqual(old, equivalent)
        self.assertIsNone(reparse(parser, base, old, equivalent))

    def test_limits(self):
        for length in (1024, 4 * 1024 * 1024):
            tree, parser = Mock(), Mock()
            tree.root_node.has_error = False
            old = b"a" * length
            outside = old[:-1] if length == 1024 else old + b"a"
            quarter = length // 4
            wide = b"b" * (quarter + 1) + old[quarter + 1:]
            for new in (old, outside, wide, old + b"a" * length):
                self.assertIsNone(reparse(parser, tree, old, new))
                self.assertIsNone(reparse(parser, tree, new, old))
            tree.copy.assert_not_called()
            parser.parse.assert_not_called()
            new = b"b" * quarter + old[quarter:]
            self.assertIs(reparse(parser, tree, old, new), parser.parse.return_value)
            parser.parse.assert_called_once()
