"""Inert drawing examples for the bounded syntax measures."""
import json
import unittest
from importlib.util import find_spec

from tree_sitter import Parser

from jstring.decision_errors import Exhausted, InvalidInput, Unsupported
from jstring.languages import grammar
from jstring.review_scope import _FUNCTIONS
from jstring.source_complexity import describe


def select(lang, source, token=None):
    root = Parser(grammar(lang)).parse(source.encode()).root_node
    if root.has_error:
        raise AssertionError(root)
    if token:
        start = root.text.index(token.encode())
        result = root.named_descendant_for_byte_range(start, start + len(token.encode()))
        if result.text != token.encode():
            raise AssertionError(result)
        return result
    pending = [root]
    while pending:
        item = pending.pop()
        if item.type in _FUNCTIONS or item.type == "case":
            return item
        pending.extend(reversed(item.named_children))
    raise AssertionError(root)


def measure(lang, source, token=None, maximum=2):
    return describe(select(lang, source, token), lang, maximum=maximum,
                    metric="halstead-volume" if token else "cyclomatic")


class SourceComplexityTests(unittest.TestCase):
    def test_function_and_expression_per_grammar(self):
        expr = "(width + 7) * width"
        body = "if (visible) { return " + expr + "; } return 0;"
        examples = {
            "java": "class Pen { int draw() {" + body + "} }",
            "javascript": "function draw() {" + body + "}",
            "typescript": "function draw(): number {" + body + "}",
            "tsx": "function draw() {" + body + "}",
            "c": "int draw() {" + body + "}",
            "cpp": "int draw() {" + body + "}",
            "go": "package pen\nfunc draw() int { if visible { return " + expr + " }; return 0 }",
            "rust": "fn draw() -> i32 { if visible { return " + expr + "; } 0 }",
            "python": "def draw():\n    if visible: return " + expr + "\n    return 0",
            "sql": "SELECT CASE WHEN visible THEN " + expr + " ELSE 0 END;",
        }
        if find_spec("tree_sitter_arkts"):
            examples["arkts"] = "function draw(): number {" + body + "}"
        for lang, source in examples.items():
            with self.subTest(lang=lang):
                result = measure(lang, source)
                self.assertEqual((result["decisions"], result["complexity"]), (1, 2))
                self.assertEqual(result["comparison"], "within-limit")
                result = measure(lang, source, expr, 10)
                self.assertEqual([result[key] for key in (
                    "operators", "operands", "distinctOperators", "distinctOperands",
                    "length", "vocabulary")], [2, 3, 2, 2, 5, 4])
                self.assertEqual(result["comparison"], "within-limit")
                self.assertNotIn("width", json.dumps(result))
                self.assertEqual(measure(lang, source, expr, 9)["comparison"], "over-limit")

    def test_written_choices(self):
        for lang, source, count in [
            ("python", "def draw():\n    if a and b: return 1 if c else 2\n    elif d: return 3", 4),
            ("javascript", "function draw(){ if(a){if(b)return;} else if(c || d) return; }", 4),
            ("java", "class Pen { void draw(){for(int i=0;i<n;i++){if(a && b) draw();}} }", 3),
            ("go", "package pen\nfunc draw(){for active { if ready { return } }}", 2),
            ("rust", "fn draw(){while active { if ready { return; } }}", 2),
            ("c", "int draw(){do { x++; } while(active); return x ? 1 : 0;}", 2),
            ("sql", "SELECT CASE WHEN x > 1 AND y > 0 THEN 2 WHEN x = 1 THEN 1 END;", 2),
        ]:
            with self.subTest(lang=lang):
                result = measure(lang, source, maximum=count)
                self.assertEqual(result["decisions"], count)
                self.assertEqual(result["comparison"], "over-limit")

    def test_volume_lexical_identity_and_nonintegral_boundary(self):
        for expr, limit, expected in [
            ("x", 0, "within-limit"), ("x + x", 3, "within-limit"),
            ("x + y", 4, "over-limit"), ("x + y", 5, "within-limit"),
            ("1 + 01", 4, "over-limit"), ("x + y", 65535, "within-limit"),
        ]:
            with self.subTest(expr=expr):
                self.assertEqual(measure("c", "int draw(){return " + expr + ";}", expr, limit)
                                 ["comparison"], expected)

    def test_unsupported(self):
        for lang, source in [
            ("python", "def draw():\n    try: pass\n    finally: pass"),
            ("python", "def draw():\n    def inner(): pass"),
            ("javascript", "function draw(){switch(x){case 1: return;}}"),
            ("javascript", "function draw(){for(;;) draw();}"),
            ("rust", "fn draw(){paint!();}"),
            ("c", "#define READY 1\nint draw(){return READY;}"),
            ("sql", "SELECT CASE x WHEN 1 THEN 1 END;"),
            ("sql", "SELECT CASE WHEN x THEN CASE WHEN y THEN 1 END END;"),
        ]:
            with self.subTest(lang=lang), self.assertRaises(Unsupported):
                measure(lang, source)
        for expr in ("-1", "x * draw()", "x && y", "x + 0.5", "x.y", "x++", "x = y"):
            with self.subTest(expr=expr), self.assertRaises(Unsupported):
                measure("javascript", "function draw(){return " + expr + ";}", expr)

    def test_limits_and_contract(self):
        for expr in ("(" * 70 + "x" + ")" * 70, "x" * 65537,
                     "x" + "/* paint */" * 4096 + "+ y"):
            with self.assertRaises(Exhausted):
                measure("javascript", "function draw(){return " + expr + ";}", expr)
        for maximum in (False, -1, 65536, 2.0):
            with self.assertRaises(InvalidInput):
                measure("python", "def draw(): pass", maximum=maximum)
