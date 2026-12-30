"""Ordinary Java labels in a drawing palette."""

from types import SimpleNamespace
import unittest

from tree_sitter import Language, Parser
import tree_sitter_java

from jstring.decision_errors import Exhausted
from jstring.finite_literal import string_token
from jstring.guard_values import UnmodeledCondition


def label(source):
    parser = Parser(Language(tree_sitter_java.language()))
    root = parser.parse(('class Palette { String ink = ' + source + '; }').encode()).root_node
    if root.has_error:
        raise AssertionError("invalid palette fixture")
    return root.named_children[0].child_by_field_name("body").named_children[0].child_by_field_name(
        "declarator").child_by_field_name("value")


class LiteralTests(unittest.TestCase):
    def test_palette_labels(self):
        self.assertEqual(string_token(label('""')), "")
        self.assertEqual(string_token(label('"青🖌"')), "青🖌")
        self.assertEqual(string_token(label(r'''"Ink\b\t\n\f\r\s\"\'\\"''')),
                         "Ink\b\t\n\f\r \"'\\")
        self.assertEqual(string_token(label(r'"\\u0041"')), r"\u0041")

    def test_octal_width(self):
        self.assertEqual(string_token(label(r'"\0\40\101\377\400\778\18"')),
                         "\0 Aÿ 0?8\x018")

    def test_source_byte_limit_includes_quotes(self):
        ink = "青" * 340 + "AB"
        self.assertEqual(string_token(label('"' + ink + '"')), ink)
        with self.assertRaises(Exhausted):
            string_token(label('"' + ink + 'C"'))

    def test_other_forms(self):
        for source in ("ink", '"""\nInk\n"""', r'"\u0041"'):
            with self.assertRaises(UnmodeledCondition):
                string_token(label(source))

    def test_bad_tokens_even_if_parser_recovers(self):
        for data in (b'"Ink\n"', b'"Ink\r"', b'"I"nk"', b'"Ink\\"', b'"\\8"',
                     b'"\\x41"', b'"\\uu0041"', b'"\xff"', b'Ink'):
            node = SimpleNamespace(type="string_literal", text=data, start_byte=0,
                                   end_byte=len(data), has_error=False)
            with self.assertRaises(UnmodeledCondition):
                string_token(node)
