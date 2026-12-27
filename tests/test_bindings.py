"""Lexical facts on small UI rendering functions."""
import unittest

from tree_sitter import Parser

from jstring.bindings import Bindings
from jstring.languages import grammar
from jstring.structure import enclosing


def locate(src, lang="python", marker="width", **options):
    data = src.encode()
    root = Parser(grammar(lang)).parse(data).root_node
    if root.has_error:
        raise AssertionError(root)
    start = data.rindex(marker.encode())
    node = root.named_descendant_for_byte_range(start, start + len(marker.encode()))
    return Bindings(enclosing(node), lang, **options), node


class TestBindings(unittest.TestCase):
    def test_local_and_parameter_across_languages(self):
        for lang, source in [
            ("java", 'class Page { void show(int pad){ final int width=12; caption(pad+width); } }'),
            ("python", 'def show(pad: int):\n    width = 12\n    caption(pad+width)'),
            ("javascript", 'function show(pad){ const width=12; caption(pad+width); }'),
            ("typescript", 'function show(pad:number){ const width=12; caption(pad+width); }'),
            ("tsx", 'const show = (pad:number) => { const width=12; return <p>{pad+width}</p>; };'),
            ("arkts", 'function show(pad:number){ const width=12; caption(pad+width); }'),
            ("go", 'package ui\nfunc show(pad int){ width:=12; caption(pad+width) }\n'),
            ("rust", 'fn show(pad:i32){ let width=12; caption(pad+width); }'),
            ("c", 'void show(int pad){ const int width=12; caption(pad+width); }'),
            ("cpp", 'void show(int pad){ constexpr int width=12; caption(pad+width); }'),
        ]:
            with self.subTest(lang=lang):
                index, node = locate(source, lang)
                report = index.describe(index.unit)
                self.assertTrue(report["complete"], report)
                pad, width = report["symbols"]
                self.assertEqual((pad["name"], pad["kind"], len(pad["reads"])), ("pad", "parameter", 1))
                self.assertEqual(index.describe(node)["symbols"], [width])
                self.assertEqual(width["reads"][0]["byteOffset"]["start"], node.start_byte)
                self.assertEqual(width["writes"], [width["declaration"]])
                self.assertEqual(index.initializer(node).text, b"12")

    def test_reassignment_and_nonlocal_names(self):
        source = '''def show():
    width = 3
    # width
    page.width = "width"
    width += 2
    caption(width=width)
'''
        index, node = locate(source)
        width, = index.describe(node)["symbols"]
        self.assertEqual([r["line"] for r in width["reads"]], [5, 6])
        self.assertEqual([r["line"] for r in width["writes"]], [2, 5])
        self.assertIsNone(index.initializer(node))

    def test_lexical_shadowing_keeps_writes_separate(self):
        source = 'function show(){ let width=8; { let width=4; width++; } caption(width); }'
        index, node = locate(source, "javascript")
        outer, inner = index.describe(index.unit)["symbols"]
        self.assertNotEqual(outer["scope"], inner["scope"])
        self.assertEqual((len(inner["reads"]), len(inner["writes"])), (1, 2))
        self.assertEqual(index.initializer(node).text, b"8")
        self.assertEqual(index.describe(node)["symbols"], [outer])

    def test_iteration_writes_and_shadowing(self):
        for lang, src in [
            ("python", "def show(items):\n    for width in items: caption(width)"),
            ("java", "class Page{ void show(int[] items){ for(int width : items) caption(width); } }"),
            ("javascript", "function show(items){ for(const width of items) caption(width); }"),
            ("go", "package ui\nfunc show(items []int){for _, width:=range items { caption(width) }}\n"),
            ("rust", "fn show(items:Vec<i32>){for width in items { caption(width); }}"),
            ("cpp", "void show(){for(auto width : items) caption(width);}"),
        ]:
            with self.subTest(lang=lang):
                index, node = locate(src, lang)
                report = index.describe(node)
                self.assertTrue(report["complete"], report)
                width, = report["symbols"]
                self.assertEqual((len(width["reads"]), len(width["writes"])), (1, 1))
                self.assertIsNone(index.initializer(node))

    def test_ambiguous_and_non_dominating_initializers(self):
        for lang, src in [
            ("python", 'def show(active):\n    if active: width=9\n    caption(width)'),
            ("python", 'def show():\n    width=9\n    def inner(): return width\n    caption(width)'),
            ("javascript", 'function show(){ const width=9; { caption(width); let width=3; caption(width); } }'),
            ("go", 'package ui\nfunc show(){ width:=9; ref:=&width; caption(width) }\n'),
            ("java", 'class Page { void show(){ int width=9; caption(width); width++; } }'),
            ("rust", 'fn show(){ let width=7; let width=3; caption(width); }'),
            ("cpp", 'void show(){ int width=3; resize(width); caption(width); }'),
        ]:
            with self.subTest(lang=lang):
                index, node = locate(src, lang)
                self.assertIsNone(index.initializer(node))

    def test_unsupported_and_bounded(self):
        for index, node in [
            locate('SELECT width FROM titles;', "sql"),
            locate('width=2\ncaption(width)', max_nodes=2),
            locate('width=2\n' + 'caption(width)\n' * 520),
            locate('width=2\nleft, right = widths\ncaption(width)'),
        ]:
            report = index.describe(node)
            self.assertFalse(report["complete"])
            self.assertTrue(report["reasons"])
            self.assertLessEqual(sum(len(s["reads"]) + len(s["writes"]) for s in report["symbols"]), 512)
