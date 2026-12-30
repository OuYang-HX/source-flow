"""Only parse hand-written palette snippets, never execute them."""
import unittest

from tree_sitter import Parser

from jstring.decision_errors import Unsupported
from jstring.languages import grammar
from jstring.sequence_managed import parse


def nodes(lang, source):
    tree = Parser(grammar(lang)).parse(source.encode())
    pending = [tree.root_node]
    accesses = []
    while pending:
        node = pending.pop()
        if node.type in {"method_declaration", "function_definition", "function_declaration"}:
            function = node
        if node.type in {"subscript", "subscript_expression", "array_access"}:
            accesses.append(node)
        pending.extend(reversed(node.named_children))
    return function, accesses


class PaletteTests(unittest.TestCase):
    def test_events(self):
        js = "function draw(){let a=[1,2];const b=a;b[1]=3;a[0]=b[1];return b[1];}"
        typed = js.replace("(){", "(): number {").replace("let a=", "let a: number[]=")
        java = "class P{public static int draw(){int[] a={1,2};int[] b=a;b[1]=3;a[0]=b[1];return b[1];}}"
        py = "def draw() -> int:\n a=[1,2]\n b=a\n b[1]=3\n a[0]=b[1]\n return b[1]"
        for lang, source in [
            ("java", java), ("java", java.replace("a={", "a=new int[]{")),
            ("python", py), ("python", py.replace(" -> int", "")),
            ("javascript", js), ("javascript", js.replace(";", "\n")),
            ("typescript", typed), ("tsx", typed), ("arkts", typed),
        ]:
            with self.subTest(lang=lang, source=source):
                fn, reads = nodes(lang, source)
                new, bind, write, copy, read = parse(lang, fn, reads[-1])
                self.assertEqual([e[0] for e in (new, bind, write, copy, read)],
                                 ["new", "bind", "write", "write", "read"])
                self.assertEqual(new[3:5], ("shared", None))
                self.assertEqual(tuple(n.text for n in new[5]), (b"1", b"2"))
                self.assertEqual((bind[2].text, bind[3].text, bind[4]), (b"b", b"a", "shared"))
                self.assertEqual(write[4].text, b"3")
                self.assertEqual(tuple(n.text for n in copy[4]), (b"b", b"1"))
                self.assertEqual((read[2].text, read[3].text), (b"b", b"1"))
                for other in [reads[-2], reads[-1].named_children[0]]:
                    self.assertRaises(Unsupported, parse, lang, fn, other)

    def test_rejections(self):
        for body in ("let a=[1,,2];", "let a=[ink()];", "let [a]=[1];",
                     "let a=[1];a=b;", "let a=[1];a[0]+=2;", "let a=[1];paint();",
                     "let a=[1];a[0]=2+3;", "let a=[1];a[0]=b[k];", "var a=[1];"):
            self.reject("javascript", "function draw(){" + body + "return a[0];}")
        self.reject("javascript", "async function draw(){let a=[1];return a[0];}")
        self.reject("typescript", "function draw():string{let a=[1];return a[0];}")
        self.reject("tsx", "function draw(){let a:string[]=[1];return a[0];}")
        self.reject("arkts", "function draw(x:number){let a=[1];return a[0];}")
        self.reject("python", "@paint\ndef draw():\n a=[1]\n return a[0]")
        self.reject("python", "def draw():\n a=[1]\n return a[0]+1")
        self.reject("java", "class P{int draw(){long[] a={1};return a[0];}}")
        self.reject("java", "class P{@Paint int draw(){int[] a={1};return a[0];}}")

    def reject(self, lang, source):
        with self.subTest(source=source):
            fn, reads = nodes(lang, source)
            self.assertFalse(fn.has_error)
            self.assertRaises(Unsupported, parse, lang, fn, reads[-1])
