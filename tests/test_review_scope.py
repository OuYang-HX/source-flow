import unittest

from tree_sitter import Parser

from jstring.languages import grammar
from jstring.review_scope import Scope, ScopeIndex


def selected(lang, source, marker="Title"):
    data = source.encode()
    root = Parser(grammar(lang)).parse(data).root_node
    if root.has_error:
        raise AssertionError(root)
    start = data.index(marker.encode())
    return root.descendant_for_byte_range(start, start + len(marker.encode()))


class TestReviewScope(unittest.TestCase):
    def test_named_scopes(self):
        for lang, src, names in [
            ("java", 'class View { String text() { return "Title"; } }', ("View", "text")),
            ("python", 'class View:\n def text(self):\n  return "Title"\n', ("View", "text")),
            ("javascript", 'class View { text() { return "Title"; } }', ("View", "text")),
            ("typescript", 'namespace UI { const show = () => "Title"; }', ("UI", "show")),
            ("tsx", 'export const show = () => <a>Title</a>;', ("show",)),
            ("arkts", 'struct View { build() { Text("Title") } }', ("View", "build")),
            ("go", 'package ui\nfunc (v *View[T]) Text() string {return "Title"}\n', ("View", "Text")),
            ("rust", 'impl View { fn text() -> &\'static str { "Title" } }', ("View", "text")),
            ("c", 'const char *text(void) {return "Title";}', ("text",)),
            ("cpp", 'const char *ui::View::text() {return "Title";}', ("ui", "View", "text")),
            ("sql", "SELECT 'Title';", ()),
        ]:
            with self.subTest(lang=lang):
                result = ScopeIndex().describe(selected(lang, src), lang)
                self.assertEqual(result.names, names)
                self.assertIsNotNone(result.digest)

    def test_identical_methods_in_distinct_classes(self):
        index = ScopeIndex()
        def scope(name):
            source = 'class %s { String text() { return "Title"; } }' % name
            return index.describe(selected("java", source), "java")
        self.assertNotEqual(scope("View").names, scope("Page").names)
        self.assertNotEqual(scope("View").digest, scope("Page").digest)

    def test_decorators_and_outer_headers_but_not_sibling_bodies(self):
        src = """@theme('dark')
class Page(English):
    def help(self):
        return "Info"
    @font('bold')
    def show(self):
        return "Title"
"""
        index = ScopeIndex()

        def scope(source):
            return index.describe(selected("python", source), "python")

        original = scope(src)
        self.assertIsNotNone(original.digest)
        for token in ("dark", "English", "bold"):
            with self.subTest(token=token):
                self.assertNotEqual(original.digest, scope(src.replace(token, "other")).digest)
        self.assertEqual(original, scope(src.replace("Info", "Other details")))

    def test_nested_function_header_and_shared_class_budget(self):
        nested = 'def outer(style):\n    def show(): return "Title"\n'
        index = ScopeIndex()
        first = index.describe(selected("python", nested), "python")
        second = index.describe(selected("python", nested.replace("style", "theme")), "python")
        self.assertNotEqual(first.digest, second.digest)

        source = ('class Page extends View { String show(){return "Title";} '
                  'String info(){return "Help";} String extra(){return "' + 'X' * 2000 + '";}}')
        data = source.encode()
        root = Parser(grammar("java")).parse(data).root_node
        index = ScopeIndex(max_bytes=90)
        for word in (b"Title", b"Help"):
            start = data.index(word)
            node = root.descendant_for_byte_range(start, start + len(word))
            self.assertIsNotNone(index.describe(node, "java").digest)

    def test_move_outside_or_edit_inside(self):
        index = ScopeIndex()
        def scope(src):
            return index.describe(selected("python", src), "python")
        body = 'def show():\n    return "Title"\n'
        self.assertEqual(scope(body), scope('# 屏幕\n' + body))
        self.assertNotEqual(scope(body).digest, scope(body.replace("return", "# label\n    return")).digest)
        self.assertNotEqual(scope('show("Title")'), scope('# page\nshow("Title")'))

    def test_cached_top_level_and_budget(self):
        source = 'show("Title")\nshow("Other")\n'
        root = Parser(grammar("python")).parse(source.encode()).root_node
        index = ScopeIndex(max_bytes=len(source))
        first, second = (index.describe(node, "python") for node in root.named_children)
        self.assertIsNotNone(first.digest)
        self.assertEqual(first, second)
        self.assertEqual(index.describe(selected("python", source), "python"), Scope((), None))

    def test_bounded_traversal_and_identifiers(self):
        for src in ['show(' * 140 + '"Title"' + ')' * 140,
                    'def ' + 'x' * 1025 + '():\n    return "Title"']:
            self.assertEqual(ScopeIndex().describe(selected("python", src), "python"), Scope((), None))

    def test_computed_names_do_not_leak_source(self):
        src = 'class View { ["header" + suffix]() { return "Title"; } }'
        self.assertEqual(ScopeIndex().describe(selected("javascript", src), "javascript").names, ("View",))
