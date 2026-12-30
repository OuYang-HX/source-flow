"""Self-contained fixtures for the classroom Boolean audit."""

import unittest

from evaluation.quality.toggle_audit import check


def audit(language, template, expression, left=0, right=0):
    before, after = template.split("@")
    start = len(before.encode())
    return check(language, before + expression + after,
                 start + left, start + len(expression.encode()) + right)


class ToggleAuditTests(unittest.TestCase):
    def test_wrappers_and_input_order(self):
        cases = {
            "java": "public class Lamp { public static boolean lit(boolean z, boolean a) { return @; } }",
            "javascript": "// 灯\nfunction lit(z,a){return @}",
            "typescript": "export function lit(z:boolean,a:boolean):boolean{return @;}",
            "tsx": "function lit(z:boolean,a:boolean){return @}",
            "arkts": "function lit(z: boolean, a: boolean): boolean {return @;}",
            "python": "# 灯\ndef lit(z: bool, a: bool) -> bool:\n    return @\n",
            "go": "package lamp\nfunc lit(z,a bool) bool { return @\n}",
            "rust": "pub fn lit(z:bool,a:bool)->bool { @ }",
            "c": "_Bool lit(_Bool z,_Bool a) { return @; }",
            "cpp": "static bool lit(bool z,bool a) {return @;}",
            "sql": "SELECT @ FROM lamps;",
        }
        expected = {"inputs": ["z", "a"], "rows": [False, True, False, False]}
        for lang, template in cases.items():
            with self.subTest(lang=lang):
                expr = {"sql": "(NOT Z AnD A)", "python": "(not z and a)"}.get(lang, "(!z && a)")
                result = audit(lang, template, expr)
                self.assertEqual(result, expected)
                self.assertTrue(all(type(value) is bool for value in result["rows"]))
                for left, right in ((1, -1), (-1, 0), (0, 1)):
                    self.assertIsNone(audit(lang, template, expr, left, right))

    def test_precedence_repeats_and_unused_parameters(self):
        self.assertEqual(audit("go", "func f(a bool,b,c bool) bool{return @}", "a || !b && c"),
                         {"inputs": ["a", "b", "c"], "rows": [False, True, False, False] + [True]*4})
        self.assertEqual(audit("rust", "fn f(x:bool,y:bool)->bool{return @;}", "!!y"),
                         {"inputs": ["x", "y"], "rows": [False, True]*2})
        self.assertEqual(audit("sql", "select @ from bulbs", "X and not x"),
                         {"inputs": ["x"], "rows": [False, False]})
        self.assertEqual(audit("python", "def f(p,q,r,s): return @", "not (p or q or r or s)"),
                         {"inputs": ["p", "q", "r", "s"], "rows": [True] + [False]*15})

    def test_abstain(self):
        for lang, template in (
            ("python", "def f(x):\nreturn @"),
            ("python", "def f(x): return @\nand x"),
            ("python", "def f(x):\n    if x: return @"),
            ("python", "def f(x:int): return @"),
            ("python", "def f(x,x): return @"),
            ("python", "def f(x,a,b,c,d): return @"),
            ("javascript", "function f(x){return /*\n*/ @;}"),
            ("javascript", "function f(x){x = true; return @;}"),
            ("go", "func f(x bool) bool{return @\n&& x}"),
            ("rust", "fn f(x:bool)->bool{@;}"),
            ("java", "class F {boolean f(boolean x){return @;}}"),
            ("cpp", "bool f(bool x){return @; return x;}"),
            ("c", "int f(_Bool x){return @;}"),
            ("sql", "select @ as y from bulbs"),
            ("sql", "select @ from bulbs b"),
            ("sql", "select @ from bulbs where x"),
            ("sql", "select @, y from bulbs"),
            ("sql", "select @ from bulbs; select x from bulbs"),
            ("other", "select @ from bulbs"),
        ):
            with self.subTest(template=template):
                self.assertIsNone(audit(lang, template, "x"))

    def test_invalid_operands_and_limits(self):
        for expr in ("", "y", "true", "x()", "x && y", "x = x", "x & x", "x ||", "(x",
                     "!"*30 + "x", "x || "*100 + "x", "x" + " "*4096):
            with self.subTest(expr=expr[:30]):
                self.assertIsNone(audit("javascript", "function f(x){return @;}", expr))
        for expr in ('"x"', "t.x", "x or y or z or a or b", "null", "x is true", "x and"):
            self.assertIsNone(audit("sql", "select @ from t", expr))
        for start, end in ((-1, 8), (7, 7), (7, 100), (7.0, 8), (None, 8)):
            self.assertIsNone(check("sql", "select x from t", start, end))
