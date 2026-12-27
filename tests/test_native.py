"""Use neutral text labels. No external build, preprocessing or execution."""
import importlib
import re
import unittest

from tree_sitter import Language, Parser

from jstring.native import evaluate


def check(lang, marked):
    raw = bytearray()
    spans = []
    for i, part in enumerate(re.split("[«»]", marked)):
        start = len(raw)
        raw.extend(part.encode())
        if i % 2:
            spans.append((start, len(raw)))
    module = importlib.import_module("tree_sitter_" + lang)
    root = Parser(Language(module.language())).parse(bytes(raw)).root_node
    if root.has_error:
        raise AssertionError(str(root))
    targets = []
    for start, end in spans:
        node = root.named_descendant_for_byte_range(start, end)
        assert (node.start_byte, node.end_byte) == (start, end)
        targets.append(node)
    results = evaluate(root, targets, lang)
    return [results[t].values for t in targets]


class NativeTests(unittest.TestCase):
    def test_go_strings_rebinding(self):
        self.assertEqual(check("go", '''package ui
            const head = "书"
            func draw(s string) {
                first := head + `签`
                var title string = first
                title += "!"
                caption(«title»)
                title = s
                caption(«title»)
                title = "new"
                caption(«title»)
            }'''), [("书签!",), (), ("new",)])

    def test_go_method_and_scopes(self):
        self.assertEqual(check("go", '''package ui
            const name = "Top"
            func (a App) draw(name string, flag bool) {
                caption(«name»)
                t := "first"
                { t := "second"; caption(«t») }
                if flag { t += "!" }
                caption(«t»)
            }'''), [(), ("second",), ("first!", "first")])

    def test_go_unknown_writes(self):
        for stmt in ["for cond { t = read() }", "modify(&t)", "f := func() { t = read() }",
                     'if flag { t = read() }', 't, another := readBoth()']:
            with self.subTest(stmt=stmt):
                src = 'package ui\nfunc f() { t := "old"; ' + stmt + '; caption(«t») }'
                self.assertEqual(check("go", src), [()])

    def test_go_parallel_assignment(self):
        self.assertEqual(check("go", '''package ui
            func f() {
                t, u := "x", "y"
                t, u = u, t
                caption(«t»)
            }'''), [()])

    def test_c_local_pointer_and_adjacent_literals(self):
        self.assertEqual(check("c", '''void draw(int flag) {
            const char *title = "A" /* gap */ "B";
            const char *label = title;
            caption(«label»);
            if (flag) label = "x"; else label = "y";
            caption(«label»);
            caption(«flag ? title : "C"»);
        }'''), [("AB",), ("x", "y"), ("AB", "C")])

    def test_c_static_const(self):
        self.assertEqual(check("c", '''static const char label[] = "New";
            void draw(void){ caption(«label»); }
            void draw2(char *label){ caption(«label»); }'''), [("New",), ()])

    def test_c_invalidate(self):
        for src in ['#define T "foo"\nvoid f(){caption(«T»);}',
                    'void f(){const char *label = "A"; edit(&label); caption(«label»);}',
                    'void f(){char label[] = "A"; label[0]=0; caption(«label»);}',
                    'void f(){const char label[2] = "AB"; caption(«label»);}',
                    'void f(){const char *label = "A"; label++; caption(«label»);}']:
            with self.subTest(src=src):
                self.assertEqual(check("c", src), [()])

    def test_cpp_string(self):
        self.assertEqual(check("cpp", r'''#include <string>
            void draw() {
                const auto title = R"tag(📄\n)tag";
                std::string label = title;
                label += "new";
                std::string copy = label + "!";
                caption(«copy»);
            }'''), [(r"📄\nnew!",)])

    def test_cpp_mutations(self):
        for stmt in ["edit(s);", "s.clear();", 'auto &ref = s; ref = "X";',
                     'if (flag) s = read();', 'while (flag) { s = read(); }']:
            with self.subTest(stmt=stmt):
                src = 'void f(){std::string s="OK"; ' + stmt + ' caption(«s»);}'
                self.assertEqual(check("cpp", src), [()])

    def test_cpp_declaration_shapes(self):
        src = '''void draw() {
            std::string a("New"), b{" tab"};
            caption(«a + b»);
            Custom title;
            title = "new";
            caption(«title»);
        }'''
        self.assertEqual(check("cpp", src), [("New tab",), ()])

    def test_rust_shadowing(self):
        self.assertEqual(check("rust", '''const TITLE: &str = "New";
            fn draw() {
                let a = TITLE;
                let a = a;
                { let a = r#"Local"#; caption(«a»); }
                caption(«a»);
            }'''), [("Local",), ("New",)])

    def test_rust_branch(self):
        self.assertEqual(check("rust", '''fn draw(flag:bool) {
            let mut t = "A";
            if flag { t = "B"; }
            caption(«t»);
            let title = if flag { "📁" } else { "📄" };
            caption(«title»);
        }'''), [("B", "A"), ("📁", "📄")])

    def test_rust_unsupported(self):
        for stmt in ['t = fetch();', 'if flag { t = fetch(); }', 'let alias = &mut t; *alias = "X";',
                     'decorate!(t);', 'let t = format!("{}!", t);']:
            with self.subTest(stmt=stmt):
                src = 'fn f(){let mut t="A"; ' + stmt + ' caption(«t»);}'
                self.assertEqual(check("rust", src), [()])

    def test_rust_block_expression_does_not_use_outer_binding(self):
        src = '''fn f() {let title = "Outer";
            let copy = { let title = "Inner"; caption(«title»); title }; }'''
        self.assertEqual(check("rust", src), [()])

    def test_rust_raw_identifier_is_same_binding(self):
        src = '''fn f() {let mut title = "Old";
            r#title = read(); caption(«title»); }'''
        self.assertEqual(check("rust", src), [()])

    def test_literal_escapes(self):
        self.assertEqual(check("c", r'''void f(){caption(«"A\tB\n"»); caption(«"\x41"»);}'''),
                         [("A\tB\n",), ()])
