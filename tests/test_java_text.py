import unittest

from jstring import Evaluator


def result(expression, *, imports="", members="", locals_="", sources=None):
    code = (f'package menu; {imports} class Panel {{ {members} '
            f'String show(String input, boolean compact) {{ {locals_} '
            f'return {expression}; }} }}').encode()
    evaluator = Evaluator({"Panel.java": code, **(sources or {})})
    start = code.rindex(expression.encode())
    return evaluator.at("Panel.java", start, start + len(expression.encode()), text=expression)


class JavaTextTests(unittest.TestCase):
    def test_inline_append_with_scoped_values(self):
        expr = 'new StringBuilder().append(prefix).append(" · ").append(label).toString()'
        value = result(expr, locals_='''
            String prefix = "今日";
            String label = input;
            if (compact) label = "简报"; else label = "详情";
        ''')
        self.assertEqual(value.values, ("今日 · 简报", "今日 · 详情"))

    def test_seed_empty_and_parentheses(self):
        for expr, expected in (
            ('new StringBuilder().toString()', ""),
            ('new java.lang.StringBuilder("书").append("签").toString()', "书签"),
            ('(new StringBuilder().append("📕")).toString().concat(" Books")', "📕 Books"),
            ('new StringBuilder("Hi").append(compact ? "!" : "!").toString()', "Hi!"),
        ):
            with self.subTest(expr=expr):
                self.assertEqual(result(expr).values, (expected,))

    def test_cross_file_text(self):
        files = {"Label.java": '''package lib;
            public class Label {
                public static final String WORD = "消息";
                public static String wrap(String s) {
                    return new StringBuilder("【").append(s).append("】").toString();
                }
            }'''}
        value = result('Label.wrap(Label.WORD)', imports="import lib.Label;", sources=files)
        self.assertEqual(value.values, ("【消息】",))

    def test_unknown_receiver_arguments_and_operations(self):
        for expr in [
            'new StringBuilder(input).toString()',
            'new StringBuilder().append(input).toString()',
            'new StringBuilder().append(12).toString()',
            'new StringBuilder().append("abc", 0, 1).toString()',
            'new StringBuilder("abc").reverse().toString()',
            'new StringBuilder().append("a")',
            'new StringBuilder().append("a").append(input).toString()',
            'new other.StringBuilder().append("abc").toString()',
            'factory.new StringBuilder().append("abc").toString()',
            'builder.append("abc").toString()',
        ]:
            with self.subTest(expr=expr):
                value = result(expr, locals_='StringBuilder builder = new StringBuilder("old");')
                self.assertEqual(value.kind, "unknown")
                self.assertNotIn("parse error", value.reason)

    def test_shadowed_constructor(self):
        expr = 'new StringBuilder().append("A").toString()'
        for context in [
            {"imports": "import ui.StringBuilder;"},
            {"imports": "import static ui.Display.StringBuilder;"},
            {"imports": "import ui.*;"},
            {"members": "static class StringBuilder {}"},
            {"locals_": "class StringBuilder {}"},
            {"sources": {"Builder.java": "package menu; class StringBuilder {}"}},
        ]:
            with self.subTest(context=context):
                value = result(expr, **context)
                self.assertEqual(value.kind, "unknown")
                self.assertNotIn("parse error", value.reason)
        full = 'new java.lang.StringBuilder().append("A").toString()'
        self.assertEqual(result(full, members="static class StringBuilder {}").values, ("A",))
        self.assertEqual(result(full, members="static class java {}").kind, "unknown")

    def test_builder_limits(self):
        long = 'new StringBuilder()' + '.append("x")' * 52 + '.toString()'
        self.assertIn("limit", result(long).reason)
        huge = 'new StringBuilder("' + 'x' * 4096 + '").append("!").toString()'
        self.assertIn("length", result(huge).reason)
