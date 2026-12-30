"""Static parsing of small palette examples."""
import importlib

import unittest
from tree_sitter import Language, Parser

from jstring.sequence_native import Unsupported, parse


C = "int draw(void){int a[3]={1,2,3}; int *b=a; b[0]=a[1]; return a[0];}"
GO = "package paint\nfunc draw() int { a := [3]int{1,2,3}; b:=a; b[0]=a[1]; return a[0] }\n"
RUST = "fn draw() -> i32 { let a = [1,2,3]; let mut b = a; b[0]=a[1]; return a[0]; }"


def nodes(lang, code):
    grammar = importlib.import_module("tree_sitter_" + lang)
    root = Parser(Language(grammar.language())).parse(code.encode()).root_node
    assert not root.has_error
    fn = root.named_children[-1]
    start = code.rindex("a[0]")
    return fn, fn.descendant_for_byte_range(start, start + 4)


PALETTE = [
    ("c", C, "native", b"3"),
    ("cpp", C.replace("void", "").replace("[3]", "[]"), "native", None),
    ("go", GO, "value", b"3"),
    ("go", GO.replace("[3]", "[]").replace("; ", "\n"), "shared", None),
    ("rust", RUST, "value", None),
]


class TestPalette(unittest.TestCase):
    def test_palette(self):
        for lang, code, storage, size in PALETTE:
            with self.subTest(lang=lang, code=code):
                fn, target = nodes(lang, code)
                new, bind, write, read = parse(lang, fn, target)
                assert [op[0] for op in (new, bind, write, read)] == ["new", "bind", "write", "read"]
                assert new[2].text == b"a" and new[3] == storage
                assert (new[4].text if new[4] else None) == size
                assert tuple(x.text for x in new[5]) == (b"1", b"2", b"3")
                assert (bind[2].text, bind[3].text) == (b"b", b"a")
                assert bind[4] == ("infer" if lang == "go" else storage)
                assert (write[2].text, write[3].text) == (b"b", b"0")
                assert tuple(x.text for x in write[4]) == (b"a", b"1")
                assert (read[2].text, read[3].text) == (b"a", b"0")
                assert parse(lang, *nodes(lang, code.replace("a[1]", "7")))[2][4].text == b"7"
                with self.assertRaises(Unsupported):
                    parse(lang, fn, read[2])


REJECT = [
    ("c", C.replace("*b=a", "*b=a+1")),
    ("cpp", C.replace("int a", "static int a")),
    ("cpp", C.replace("a[1]", "shade()")),
    ("c", C.replace("void", "int x")),
    ("go", GO.replace("[3]int", "[3]byte")),
    ("go", GO.replace("b[0]", "b[i]")),
    ("rust", RUST.replace("mut ", "")),
    ("rust", RUST.replace("1,2,3", "1;3")),
    ("rust", RUST.replace("return", "paint!(); return")),
]


class TestReject(unittest.TestCase):
    def test_reject(self):
        for lang, code in REJECT:
            with self.subTest(lang=lang, code=code):
                with self.assertRaises(Unsupported):
                    parse(lang, *nodes(lang, code))
