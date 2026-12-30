import unittest

from jstring import Inspector
from jstring.boolean_expression import extract
from jstring.structure import enclosing


samples = {
    "java": "class Ink { static boolean paint(boolean a, boolean b) { %s } }",
    "js": "function paint(a, b) { %s }",
    "ts": "function paint(a:boolean, b:boolean):boolean { %s }",
    "py": "def paint(a: bool, b):\n    %s",
    "go": "package ink\nfunc paint(a, b bool) bool { %s }",
    "c": "_Bool paint(_Bool a, _Bool b) { %s }",
    "cpp": "bool paint(bool a, bool b) { %s }",
    "rs": "fn paint(a:bool, b:bool) -> bool { %s }",
}
samples["tsx"] = samples["ets"] = samples["ts"]


def inspect_expression(ext, source, expression, names=("a", "b")):
    file = "ink." + ext
    view = Inspector({file: source})
    start = source.encode().rindex(expression.encode())
    node = view.evaluator.exact_node(file, start, start + len(expression.encode()))
    assert node is not None
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    return extract(view._ensure_flow(), file, node, unit, names)


class BooleanExpressionTests(unittest.TestCase):
    def test_expression_and_condition(self):
        a, b = ("input", 0), ("input", 1)
        expected = ("or", ("and", ("not", a), ("eq", b, ("constant", True))), ("ne", a, b))
        for ext, template in samples.items():
            expression = "(!a && (b == true)) || (a != b)"
            if ext == "py":
                expression = "(not a and (b == True)) or (a != b)"
            for stmt in ("return (%s);", "if (%s) { return a; } return b;"):
                if ext == "py" and stmt.startswith("if"):
                    stmt = "if (%s): return a"
                if ext == "go" and stmt.startswith("if"):
                    stmt = "if (%s) { return a }; return b"
                with self.subTest(ext=ext, stmt=stmt):
                    formula, declarations, uses = inspect_expression(ext, template % (stmt % expression), expression)
                    self.assertEqual(formula, expected)
                    self.assertEqual([d.text for d in declarations], [b"a", b"b"])
                    self.assertEqual([i for i, _ in uses], [0, 1, 0, 1])
                    self.assertEqual([n.text for _, n in uses], [b"a", b"b", b"a", b"b"])

    def test_spellings(self):
        for ext, expression, op in [("js", "a === b", "eq"), ("ts", "a !== b", "ne"),
                                    ("c", "(!a) == b", "eq"), ("cpp", "a and b", "and")]:
            template = samples[ext].replace("_Bool", "bool")
            formula, _, _ = inspect_expression(ext, template % ("return " + expression + ";"), expression)
            self.assertEqual(formula[0], op)

    def test_input_and_file_bounds(self):
        names = tuple("ink" + str(i) for i in range(17))
        for size in (16, 17):
            source = "function paint(" + ", ".join(names[:size]) + ") { return ink0; }"
            if size == 16:
                _, declarations, uses = inspect_expression("js", source, "ink0", names[:size])
                self.assertEqual(len(declarations), 16)
                self.assertEqual(len(uses), 1)
            else:
                with self.assertRaises(ValueError):
                    inspect_expression("js", source, "ink0", names)
        with self.assertRaises(ValueError):
            inspect_expression("cpp", " " * 65536 + samples["cpp"] % "return a;", "a")
        with self.assertRaises(ValueError):
            inspect_expression("rs", "type bool = Ink;\n" + samples["rs"] % "return a;", "a")

    def test_condition_in_procedure(self):
        for ext, original, replacement in [
            ("java", "boolean paint", "void paint"), ("c", "_Bool paint", "int paint"),
            ("cpp", "bool paint", "void paint"), ("go", ") bool", ")"),
            ("rs", " -> bool", ""), ("ts", "):boolean", "):void"),
        ]:
            with self.subTest(ext=ext):
                stmt = "if (a && b) { return 1; } return 0;" if ext == "c" else "if (a && b) {}"
                source = samples[ext].replace(original, replacement) % stmt
                self.assertEqual(inspect_expression(ext, source, "a && b")[0][0], "and")

    def test_rejections(self):
        for ext, stmt, selected in [
            ("py", "return a == b == a", "a == b == a"),
            ("js", "return a || b;", "b"),
            ("js", "return a || b; function a() {}", "a || b"),
            ("js", "return a && paint(b);", "a && paint(b)"),
            ("ts", "return a = b;", "a = b"),
            ("cpp", "return a & b;", "a & b"),
            ("go", "if a := b; a { return b }", "a"),
            ("java", "a = b; return a;", "a"),
            ("rs", "return !red;", "!red"),
            ("py", "return " + "not " * 66 + "a", "not " * 66 + "a"),
        ]:
            with self.subTest(ext=ext, stmt=stmt), self.assertRaises(ValueError):
                inspect_expression(ext, samples[ext] % stmt, selected)
        for ext, original, replacement in [
            ("java", "static ", ""), ("java", "boolean b", "Boolean b"),
            ("cpp", "bool a", "bool &a"), ("c", "_Bool b", "int b"),
            ("rs", "a:bool", "mut a:bool"), ("py", "a: bool", "a: int"),
            ("js", "a, b", "a, a"), ("ts", "b:boolean", "b:boolean=true"),
            ("go", "b bool", "b int"),
        ]:
            with self.subTest(ext=ext, change=replacement), self.assertRaises(ValueError):
                inspect_expression(ext, samples[ext].replace(original, replacement) % "return a;", "a")
        with self.assertRaises(ValueError):
            inspect_expression("c", "#define a b\n" + samples["c"] % "return a;", "a")
        with self.assertRaises(ValueError):
            inspect_expression("js", samples["js"] % "return a;", "a", ("b", "a"))


if __name__ == "__main__":
    unittest.main()
