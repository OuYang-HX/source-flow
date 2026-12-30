"""Drawing class examples are parsed as text only."""
import unittest

from tree_sitter import Parser

from jstring.decision_errors import Exhausted, Unsupported
from jstring.languages import grammar
from jstring.loop_syntax import recognize


def drawings():
    for lang in ("c", "cpp", "java", "javascript", "typescript", "tsx", "arkts"):
        native = lang in {"c", "cpp", "java"}
        arg = "int n" if native else "n" if lang == "javascript" else "n: number"
        prefix = "void" if native else "function"
        decl = "int" if native else "let"
        body = (f"for ({decl} i=0; i<n; i++) {{"
                f"for ({decl} j=0; j<=i; j+=1) {{ {decl} dot=j; }} }}")
        code = f"{prefix} draw({arg}) {{ {body} }}"
        yield lang, "class Canvas { " + code + " }" if lang == "java" else code
    yield "go", "package art\nfunc draw(n int) { for i:=0; i<n; i++ { for j:=0; j<=i; j++ {} } }\n"
    yield "python", "def draw(n: int):\n    for i in range(n):\n        for j in range(0, i+1):\n            dot = j\n"
    yield "rust", "fn draw(n: i32) { for i in 0..n { for j in 0..=i { let dot = j; } } }"


def tree(lang, code):
    return Parser(grammar(lang)).parse(code.encode()).root_node


def loops(lang, code):
    root = tree(lang, code)
    assert not root.has_error, root
    pending = [root]
    result = []
    while pending:
        node = pending.pop()
        if node.type in {"for_expression", "for_statement"}:
            result.append(node)
        pending.extend(reversed(node.named_children))
    return result


class DrawingLoops(unittest.TestCase):
    def test_chain(self):
        expected = (("input", 0, False), ("index", 0, True))
        for lang, code in drawings():
            with self.subTest(lang=lang):
                outer, inner = loops(lang, code)
                self.assertEqual(recognize(lang, outer), expected)
                if lang == "rust":
                    self.assertEqual(recognize(lang, outer.parent), expected)
                with self.assertRaises(Unsupported):
                    recognize(lang, inner)
                other = code.replace("i<n", "i<width").replace("range(n)", "range(width)").replace(
                    "0..n", "0..width")
                with self.assertRaises(Unsupported):
                    recognize(lang, loops(lang, other)[0])

    def test_reject(self):
        for lang, code in [
            ("python", "def range(n):\n for i in range(n): pass"),
            ("python", "def draw(n):\n for i in range(n): range = i"),
            ("python", "def draw(n):\n for i in range(n): n = i"),
            ("python", "def draw(n):\n for i in range(n+2): pass"),
            ("python", "def draw(n):\n for i in range(n): pass\n return"),
            ("rust", "fn draw(n: i32) { for i in 0..n { let i = i; } }"),
            ("rust", "fn draw(n: i32) { for i in 0..n as i32 {} }"),
            ("go", "func draw(n int) { for i:=0; i<n; i++ { break } }\n"),
            ("c", "#define DOT 3\nvoid draw(int n){for(int i=0;i<n;i++){}}"),
            ("cpp", "void draw(int n){for(int i=0;i<n;i++){i++;}}"),
            ("javascript", "async function draw(n){for(let i=0;i<n;i++){}}"),
            ("typescript", "function draw(n: any){for(let i=0;i<n;i++){}}"),
            ("java", "class Canvas { void draw(int n){for(int i=0;i<n;i++){return;}} }"),
        ]:
            with self.subTest(code=code), self.assertRaises(Unsupported):
                recognize(lang, loops(lang, code)[0])

    def test_limits(self):
        for lang, code, maximum in [
            ("c", "void draw(int n){for(int i=0;i<=MAX;i++){}}", 32766),
            ("python", "def draw(n):\n for i in range(MAX+1): pass", 1000000),
        ]:
            outer, = loops(lang, code.replace("MAX", str(maximum)))
            self.assertEqual(recognize(lang, outer), (("constant", maximum, True),))
            with self.assertRaises(Unsupported):
                recognize(lang, loops(lang, code.replace("MAX", str(maximum + 1)))[0])

    def test_depth_and_tree_budgets(self):
        code = "def draw(n):\n" + "".join(
            " " * k + f"for {name} in range(n):\n" for k, name in enumerate("abcdef", 1))
        self.assertEqual(len(recognize("python", loops("python", code + "       pass")[0])), 6)
        with self.assertRaises(Unsupported):
            recognize("python", loops("python", code + "       for g in range(n): pass")[0])
        for extra in ["#" + "x" * 65536, "pass\n" * 2048, "(" * 70 + "1" + ")" * 70]:
            with self.assertRaises(Exhausted):
                recognize("python", loops("python", code + "       pass\n" + extra)[0])
