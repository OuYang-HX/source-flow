import json
import unittest
from pathlib import Path

from jstring import Evaluator

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def query(src, expr):
    start = src.encode().rindex(expr.encode())
    return start, start + len(expr.encode()), expr


def return_value(expr, declarations=""):
    src = "class Page {" + declarations + " String draw(boolean flag) {return " + expr + ";}}"
    ev = Evaluator({"Page.java": src})
    return ev.at_many("Page.java", [query(src, expr)])[0]


class EngineTests(unittest.TestCase):
    def test_ast_grep_example(self):
        sources = {"examples/" + p.relative_to(EXAMPLES).as_posix(): p.read_bytes()
                   for p in (EXAMPLES / "src").glob("*/*.java")}
        matches = [json.loads(line) for line in (EXAMPLES / "matches.ndjson").read_text(encoding="utf-8").splitlines()]
        queries = []
        for hit in matches:
            expr = hit["metaVariables"]["single"]["TITLE"]
            span = expr["range"]["byteOffset"]
            queries.append((span["start"], span["end"], expr["text"]))
        e = Evaluator(sources)
        file = matches[0]["file"]
        vals = e.at_many(file, queries)
        self.assertEqual([v.values for v in vals], [
            ("收件箱",), ("【收件箱】",), (), ("【今日简报】",), ("小窗", "全屏"), ("退出",), ()
        ])
        self.assertEqual([v.kind for v in vals],
                         ["constant", "constant", "unknown", "constant", "finite", "constant", "unknown"])
        self.assertTrue(all(v.reason for v in vals if not v.values))
        self.assertEqual(e.at_position(file, 17, 17), vals[3])
        self.assertEqual(e.at_many(file, reversed(queries)), vals[::-1])

    def test_strings(self):
        for expr, expected in [
            ('""', ""), ('"本".concat("地")', "本地"), ('(("Tab")) + " 👋"', "Tab 👋"),
            (r'"a\tb\nc\sd"', "a\tb\nc d"), (r'"\\t\""', '\\t"'), (r'"\141\07\50"', "a\x07("),
        ]:
            with self.subTest(expr=expr):
                self.assertEqual(return_value(expr).values, (expected,))

    def test_ternary_and_join(self):
        self.assertEqual(return_value('flag ? "a" : "a"').values, ("a",))
        self.assertEqual(set(return_value('"<" + (flag ? "a" : "b") + ">"').values), {"<a>", "<b>"})
        self.assertEqual(return_value('flag ? "a" : other()').kind, "unknown")
        self.assertEqual(return_value('true ? "a" : other()').values, ("a",))

    def test_limit_does_not_truncate(self):
        self.assertIn("length", return_value('"' + 'x' * 4096 + '" + "x"').reason)
        expr = ' + '.join('(flag ? "0" : "1")' for _ in range(4))
        self.assertIn("candidate", return_value(expr).reason)
        self.assertIn("depth", return_value(' + '.join(['"x"'] * 60)).reason)

    def test_callsite_cache_and_snapshot(self):
        a = '''package x; import y.Names;
        class Page {
            void f(String t) {
                String copy = Names.TITLE;
                render(Names.box(copy));
                render(Names.box(t));
                render(Names.box("next"));
            }
        }'''
        b = '''package y; public class Names {
            public static final String TITLE = "now";
            public static String box(String s) { return "[" + s + "]"; }
        }'''
        queries = [query(a, x) for x in ('Names.box(copy)', 'Names.box(t)', 'Names.box("next")')]
        sources = {"a": a, "b": b}
        first = Evaluator(sources)
        sources["b"] = b.replace("now", "later")
        second = Evaluator(sources)
        self.assertEqual([r.values for r in first.at_many("a", queries)], [("[now]",), (), ("[next]",)])
        self.assertEqual(second.at_many("a", queries)[0].values, ("[later]",))
        self.assertEqual(Evaluator({"a": a}).at_many("a", queries)[0].kind, "unknown")

    def test_cross_file_nested_calls(self):
        lib = '''package form; public interface Text {
            String FALLBACK = "ok";
            static String pair(String a, String b) { return a + "/" + b; }
            static String home() { return pair(FALLBACK, "home"); }
        }'''
        src = 'import static form.Text.home; class App {String title(){return home();}}'
        v, = Evaluator({"lib": lib, "app": src}).at_many("app", [query(src, "home()")])
        self.assertEqual(v.values, ("ok/home",))

    def test_cycles(self):
        self.assertIn("cyclic", return_value('title()', 'static String title(){return title();}').reason)
        self.assertIn("cyclic", return_value('A', 'static final String A = Page.B, B = A;').reason)

    def test_effects_in_summaries(self):
        method = 'static String f(String s) {return ((s = "new") != null) ? s : s;}'
        self.assertEqual(return_value('f("old")', method).kind, "unknown")

    def test_field_initialization_order(self):
        for first in ['"[" + Page.LATE + "]"', 'label()']:
            src = f'''static final String EARLY = {first};
                static final String LATE = "Open".concat("!");
                static String label() {{return "[" + LATE + "]";}}'''
            with self.subTest(first=first):
                self.assertIn("field initializer", return_value("EARLY", src).reason)
        fields = 'static final String EARLY = Page.LATE + "!", LATE = "Open";'
        self.assertEqual(return_value("EARLY", fields).values, ("Open!",))

    def test_switch_local_in_field_initializer(self):
        src = '''class App { static final String title="Home";
            static final String menu=switch("x"){
                default -> {String title="Tools"; yield title;}
            }; }'''
        v, = Evaluator({"app": src}).at_many("app", [query(src, "title")])
        self.assertEqual(v.kind, "unknown")

    def test_format_character_in_identifier_does_not_bypass_shadowing(self):
        src = 'class App { static final String title="Home"; String draw(String ti\u200dtle){return title;} }'
        v, = Evaluator({"app": src}).at_many("app", [query(src, "title")])
        self.assertEqual(v.kind, "unknown")
        self.assertEqual(return_value('"a\u200db"').values, ("a\u200db",))

    def test_package_shadowed_by_wildcard_import(self):
        src = 'package ui; import other.*; class App { String draw(){return labels.Words.CAPTION;} }'
        e = Evaluator({"app": src,
            "other": '''package other; public class labels {
                public static class Words {public static final String CAPTION="Tools";} }''',
            "labels": 'package labels; public class Words {public static final String CAPTION="Home";}'})
        v, = e.at_many("app", [query(src, "labels.Words.CAPTION")])
        self.assertEqual(v.kind, "unknown")

    def test_invalid_inputs(self):
        invalid = {"bad": b"\xff", "lex": r'class T { /* \u000a */ }', "parse": 'class T { "x" '}
        e = Evaluator(invalid)
        for key, fragment in [("bad", "UTF-8"), ("parse", "parse"), ("lex", "Unicode"),
                              ("other", "not provided")]:
            self.assertIn(fragment, e.at(key, 0, 1).reason)

    def test_ranges_and_utf8(self):
        src = 'class T {String show() { return "😀标题"; }}'
        e = Evaluator({"A": src})
        start, end, label = query(src, '"😀标题"')
        self.assertEqual(e.at("A", start, end, text=label).values, ("😀标题",))
        self.assertEqual(e.at_position("A", 1, src.index("标") + 1).values, ("😀标题",))
        for offset in [(start + 1, end), (start + 2, end), (start, end + 1),
                       (start, start), (-1, start), (False, 1)]:
            self.assertEqual(e.at("A", *offset).kind, "unknown")
        for wrong in ["😀", "\ud800", 42]:
            self.assertEqual(e.at("A", start, end, text=wrong).kind, "unknown")
