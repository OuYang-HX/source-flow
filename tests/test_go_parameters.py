"""Syntax-only checks with synthetic Go signatures."""
import unittest

from tree_sitter import Language, Parser
import tree_sitter_go

from jstring.go_parameters import named_groups


def parameters(source):
    parser = Parser(Language(tree_sitter_go.language()))
    tree = parser.parse(f"package sample\nfunc visit({source}) {{}}\n".encode())
    return tree.root_node.named_children[-1].child_by_field_name("parameters")


class NamedGroupsTest(unittest.TestCase):
    def test_shared_types(self):
        for size in (*range(1, 41), 64, 128, 256):
            with self.subTest(size=size):
                names = [f"item{i}" for i in range(size)]
                params = parameters(", ".join(names) + " bool,")
                original = params.text
                ((nodes, typ),) = named_groups(params)
                self.assertEqual([n.text.decode() for n in nodes], names)
                self.assertEqual(typ.text, b"bool")
                self.assertEqual(params.text, original)
                self.assertTrue(all(n.parent.parent == params for n in (*nodes, typ)))

    def test_multiple_groups(self):
        groups = [(["开始"], "int"), ([f"左{i}" for i in range(32)], "*Point"),
                  (["右", "α٢"], "map[string][]byte"), (["done"], "bool")]
        source = ",\n".join(", /* note */ ".join(names) + " " + typ
                             for names, typ in groups)
        result = named_groups(parameters("\n" + source + ", // end\n"))
        self.assertEqual([([n.text.decode() for n in names], t.text.decode())
                          for names, t in result], groups)

    def test_rejected(self):
        for source in ("", "A", "A, B", "a int, B", "a, b int, C,",
                       "pkg.A, b int", "*A, b int", "(A), b int", "[]A, b int",
                       "a, a int", "a int, a bool", "_ int", "x _", "_, b bool",
                       "a ...int", "a, b ...int", "a,, b int", "a int\n",
                       "x /*\n*/ int", "0x2, b int", "func, b int",
                       "a" * 257 + " int",
                       ", ".join(f"v{i}" for i in range(257)) + " int"):
            with self.subTest(source=source[:60]), self.assertRaises(ValueError):
                named_groups(parameters(source))
