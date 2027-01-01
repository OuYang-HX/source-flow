"""Small independent declaration examples for the Java result lookup."""

import unittest

from tree_sitter import Parser

from jstring.languages import grammar
from jstring.result_shapes import JavaResults


def _lesson(source):
    data = source.encode()
    root = Parser(grammar("java")).parse(data).root_node
    if root.has_error:
        raise AssertionError(root)
    method = None
    calls = []
    pending = [root]
    while pending:
        node = pending.pop()
        if node.type == "method_declaration" and node.child_by_field_name("name").text == b"paint":
            method = node
        if node.type == "method_invocation":
            calls.append(node)
        pending.extend(reversed(node.named_children))
    if not method or not calls:
        raise AssertionError(source)
    return JavaResults(method), calls


class ResultShapesTest(unittest.TestCase):
    def test_fixed_arity_and_evidence(self):
        source = """// 色板
            class Studio {
                void paint() { tone(); this.tone(2); Brush.mark(); new Brush().ink(); }
                int tone() { return 1; }
                void tone(int n) {}
            }
            class Brush {
                static boolean mark() { return true; }
                int[] ink() { return new int[]{2}; }
            }"""
        index, calls = _lesson(source)
        self.assertEqual(len(calls), 4)
        for call, expected, declaration in zip(calls, ("value", "void", "value", "value"),
                                               (b"int tone", b"void tone", b"boolean mark", b"int[] ink")):
            shape, evidence = index.classify(call)
            self.assertEqual(shape, expected)
            hint, = evidence
            start = source.encode().index(declaration)
            self.assertEqual(hint.byte_range, (start, start + len(declaration.split()[0])))
            self.assertEqual(index.classify(call), (shape, evidence))

    def test_local_scope_and_parameter(self):
        index, calls = _lesson("""
            class Brush { int apply() { return 1; } }
            class Pad { void apply() {} }
            class Studio {
                void paint(Brush tip) {
                    tip.apply();
                    { Pad pen = new Pad(); pen.apply(); }
                    pen.apply();
                    { Brush pen = new Brush(); pen.apply(); }
                }
            }""")
        self.assertEqual([index.classify(c)[0] for c in calls],
                         ["value", "void", "unknown", "value"])

    def test_unknown_receivers_and_boundaries(self):
        for source in (
            "class A { void paint(Missing tray) { tray.mark(); } void mark() {} }",
            "class A { void paint() { B.mark(); } } class B { void mark() {} }",
            "class A { void paint() { new B().mark(); } } class B { private void mark() {} }",
            "class A { void paint() { B.mark(); } B B; } class B { static void mark() {} }",
            "class A { void paint(B B) { B.mark(); } } class B { static void mark() {} }",
            "class A { void paint(B[] tray) { tray.mark(); } } class B { void mark() {} }",
            "class A { void paint() { class B { void mark() {} } new B().mark(); } }",
            "class A { void paint() { new B() {}.mark(); } } class B { void mark() {} }",
            "class A { void paint() { layer.brush.mark(); } void mark() {} }",
            "class A { static void paint() { mark(); } void mark() {} }",
            "class A { void paint() { mark(1); } void mark() {} }",
            "class A { void paint() { mark(1); } void mark(int n) {} int mark(long n) { return 2; } }",
            "class A { void paint() { mark(); } void mark(int... n) {} void mark() {} }",
            "class A { void paint() { mark(); } <T> void mark() {} }",
            "class A<T> { void paint() { mark(); } void mark() {} }",
            "class A extends Pad { void paint() { mark(); } void mark() {} }",
            "import static art.Pad.*; class A { void paint() { mark(); } void mark() {} }",
        ):
            with self.subTest(source=source):
                index, calls = _lesson(source)
                self.assertEqual(index.classify(calls[0]), ("unknown", ()))

    def test_selected_method_only(self):
        source = "class A { void paint() { mark(); } void sketch() { mark(); } void mark() {} }"
        index, calls = _lesson(source)
        self.assertEqual(index.classify(calls[1]), ("unknown", ()))
        _, other = _lesson(source)
        self.assertEqual(index.classify(other[0]), ("unknown", ()))
        self.assertEqual(index.classify(calls[0])[0], "void")

    def test_call_budget_and_cache(self):
        source = "class A { void mark() {} void paint() {" + "mark();" * 257 + "} }"
        index, calls = _lesson(source)
        for call in calls[:256]:
            self.assertEqual(index.classify(call)[0], "void")
        self.assertEqual(index.classify(calls[256]), ("unknown", ()))
        self.assertEqual(index.classify(calls[0])[0], "void")
