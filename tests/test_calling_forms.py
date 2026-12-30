"""Parse inert examples only."""
import unittest

from tree_sitter import Parser

from jstring.calling_forms import Unsupported, c_environment, python_formal
from jstring.languages import grammar


def formal(source):
    root = Parser(grammar("python")).parse(b"def f(" + source + b"): pass").root_node
    return root.named_children[0].child_by_field_name("parameters").named_children[0]


def environment(source):
    return c_environment(source, Parser(grammar("c")).parse(source).root_node)


class CallingForms(unittest.TestCase):
    def test_formal_identity(self):
        plain = formal(b"flag")
        self.assertEqual(python_formal(plain), (plain, True, None))
        for kind in (b"bool", b"int", b"Label", b"Bool", b"None"):
            param = formal(b"value: " + kind)
            name, boolean, assumption = python_formal(param)
            self.assertEqual(name, param.named_children[0])
            self.assertEqual(name.text, b"value")
            self.assertEqual(boolean, kind == b"bool")
            if kind != b"None":
                self.assertIn("without side effects", assumption)

    def test_unsupported_formals(self):
        for source in (b"x=False", b"x: bool=False", b"*x", b"**x", b"*x: bool",
                       b"x: kind()", b"x: ns.bool", b"x: list[int]", b"x: 'bool'",
                       b"x: bool | int", b"x: (bool)"):
            with self.subTest(source=source), self.assertRaises(Unsupported):
                python_formal(formal(source))

    def test_c_environment(self):
        fn = b"void f(bool ready) {}\n"
        self.assertIsNone(environment(b"void f(_Bool ready) {}\n"))
        for prefix in (b"#include <stdbool.h>\n", b"/* class */\n  # include<stdbool.h>\r\n"):
            self.assertIn("standard C", environment(prefix + fn))

    def test_preprocessing_boundaries(self):
        header = b"#include <stdbool.h>\n"
        for source in (header * 2, b'#include "stdbool.h"\n', b"#include <stdio.h>\n",
                       b"#define FLAG 1\n" + header, b"#if 1\n" + header + b"#endif\n",
                       b"void f(void) {\n" + header + b"}", header + b"void bool(void) {}",
                       b"void f(void) {}\n" + header, b"/* # */", b"/* %: */",
                       b"/* ?? */", b"/* \\ */", b"/* \0 */", b" " * 262145):
            with self.subTest(source=source[:50]), self.assertRaises(Unsupported):
                environment(source)
