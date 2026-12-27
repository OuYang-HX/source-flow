import json
import unittest

from tree_sitter import Parser

from jstring.languages import LANGUAGES, grammar
from jstring.scalar import scalar


_CONTEXT = {
    "python": ("title = ", "\n"),
    "java": ("class Panel { Object title = ", "; }"),
    "cpp": ("auto title = ", ";"),
    "c": ("int title = ", ";"),
    "go": ("package panel\nvar title = ", "\n"),
    "rust": ("fn panel() { let title = ", "; }"),
    "sql": ("SELECT ", " AS title;"),
}


def expression(language, text):
    prefix, suffix = _CONTEXT.get(language, ("const title = ", ";"))
    source = (prefix + text + suffix).encode()
    root = Parser(grammar(language)).parse(source).root_node
    start = len(prefix.encode())
    node = root.named_descendant_for_byte_range(start, start + len(text.encode()))
    assert not root.has_error and node.text == text.encode(), (language, text, root)
    return node


class ScalarTests(unittest.TestCase):
    def known(self, language, text, expected, bindings=None):
        fact = scalar(expression(language, text), language, bindings=bindings)
        kind = {type(None): "null", int: "integer", bool: "boolean", float: "float",
                str: "string", list: "array", dict: "object"}[type(expected)]
        self.assertEqual(fact, {"complete": True, "reasons": [], "kind": kind, "value": expected})
        self.assertEqual(json.loads(json.dumps(fact, allow_nan=False)), fact)
        return fact

    def unknown(self, language, text, bindings=None):
        fact = scalar(expression(language, text), language, bindings=bindings)
        self.assertFalse(fact["complete"])
        self.assertEqual(fact["kind"], "unknown")
        self.assertTrue(fact["reasons"])
        self.assertNotIn("value", fact)

    def test_basic_literals_and_arithmetic_all_grammars(self):
        for lang in LANGUAGES:
            with self.subTest(language=lang):
                self.known(lang, "(3 + 2) * 4", 20)
                self.known(lang, "True" if lang == "python" else "true", True)
                self.known(lang, "False" if lang == "python" else "false", False)
                self.known(lang, "1.5", 1.5)
                self.known(lang, "12 <= 16", 1 if lang == "c" else True)
                if lang == "rust":
                    self.unknown(lang, "None")
                else:
                    null = {"python": "None", "c": "NULL", "cpp": "nullptr", "go": "nil",
                            "sql": "NULL"}.get(lang, "null")
                    self.known(lang, null, None)

    def test_operators_and_conditions(self):
        for lang in ("java", "c", "cpp", "javascript", "typescript", "tsx", "arkts"):
            self.known(lang, "(!false && 8 > 3) ? 0x10 + 2 : 7", 18)
        self.known("go", "!(2 == 3) && true", True)
        self.known("python", "2 if True and not False else dynamic()", 2)
        self.known("python", "False and dynamic()", False)
        self.known("python", "3 is not None", True)
        self.known("typescript", "true || dynamic()", True)
        self.known("typescript", "null ?? 7", 7)
        self.known("javascript", "false ?? true", False)
        self.known("rust", "if false { 3 } else { 4 }", 4)
        self.known("sql", "CASE WHEN 2 = 3 OR NOT TRUE THEN 1 ELSE 2 END", 2)
        self.known("sql", "TRUE AND NOT FALSE", True)
        self.unknown("sql", "TRUE || FALSE")
        self.unknown("sql", "'home' || 'page'")
        self.known("sql", "NULL IS NULL", True)
        self.unknown("sql", "NULL = NULL")
        self.unknown("java", "true ? 1 : 1.5")
        self.unknown("python", "1 < 2 < 3")
        self.unknown("python", "3 is 3")
        self.unknown("python", "3 is not 5")
        self.unknown("cpp", "false && dynamic()")
        self.unknown("javascript", "true && dynamic()")
        self.unknown("javascript", "1 == '1'")

    def test_numeric_boundaries(self):
        self.known("java", "1_000 + 010", 1008)
        self.known("python", "0b101 + 0o11", 14)
        self.known("python", "-7 // 3", -3)
        self.known("python", "-7 % 3", 2)
        self.known("java", "-7 % 3", -1)
        self.known("java", "8 / 2", 4)
        self.known("javascript", "5 / 2", 2.5)
        self.known("python", "1.25 + 0.5", 1.75)
        for lang, text in (("java", "2147483647 + 1"), ("java", "0xffffffff"),
                           ("cpp", "32767 + 1"), ("c", "1U"), ("java", "8 / 3"),
                           ("python", "1 / 3"), ("sql", "5 / 2"), ("rust", "255u8 + 1"),
                           ("python", "2 ** 400"), ("go", "100 % 0"), ("java", "1 / 0"),
                           ("javascript", "9007199254740991 + 1"), ("typescript", "5n"),
                           ("javascript", "-0"), ("javascript", "0 * -1"),
                           ("python", "1e9999999999"), ("java", "0.1")):
            with self.subTest(language=lang, expression=text):
                self.unknown(lang, text)

    def test_go_predeclared_names_can_be_shadowed(self):
        def last(source, name):
            data = ("package ui\n" + source + "\n").encode()
            root = Parser(grammar("go")).parse(data).root_node
            self.assertFalse(root.has_error, root)
            start = data.rindex(name.encode())
            return scalar(root.named_descendant_for_byte_range(start, start + len(name)), "go")

        for source, name in [
            ("func align(){ true := false; display(true) }", "true"),
            ("func align(){ nil := 3; display(nil) }", "nil"),
            ("func align(false bool){ display(false) }", "false"),
            ("const false, true = 1, 2\nfunc align(){ display(true) }", "true"),
            ("var nil = 3\nfunc align(){ display(nil) }", "nil"),
            ("func align(rows []bool){ for _, false := range rows { display(false) } }", "false"),
            ("func align(){ if true := 3; true > 1 { display(true) } }", "true"),
            ("func align(){ var true bool; display(true) }", "true"),
            ("func align(){ select{case nil := <-updates: display(nil)} }", "nil"),
            ("func align(x any){ switch nil := x.(type) {case int: display(nil)} }", "nil"),
        ]:
            with self.subTest(source=source):
                fact = last(source, name)
                self.assertFalse(fact["complete"])
                self.assertIn("shadowed", fact["reasons"][0])
                self.assertNotIn("value", fact)
        self.assertIs(last("func other(true bool) {}\nfunc align(){display(true)}", "true")["value"], True)
        self.assertIs(last("func align(){ true := 3; display(false) }", "false")["value"], False)
        self.assertIsNone(last("func align(){ display(nil) }", "nil")["value"])
        large = "var n = 3\n" * 1024 + "func align(){ display(true) }"
        self.assertIn("limit", last(large, "true")["reasons"][0])

    def test_caller_supplied_facts(self):
        binding = {"count": self.known("java", "2 * 3", 6)}
        for lang in LANGUAGES:
            with self.subTest(language=lang):
                self.known(lang, "count + 2", 8, binding)
                self.unknown(lang, "count + 2")
        for fact in ({}, {"complete": False, "kind": "integer", "value": 7},
                     {"complete": True, "kind": "integer", "value": True},
                     {"complete": True, "kind": "float", "value": float("inf")},
                     {"complete": True, "kind": "string", "value": "\ud800"}):
            self.unknown("python", "count", {"count": fact})
        recursive = []
        recursive.append(recursive)
        self.unknown("python", "labels", {"labels": {"complete": True, "kind": "array",
                                                    "value": recursive}})

    def test_configuration_literals(self):
        self.known("typescript", '{title: "首页", tabs: [false, null, 1 + 1],}',
                   {"title": "首页", "tabs": [False, None, 2]})
        self.known("python", "{'active': True, 'days': [1, 3, 5]}", {"active": True, "days": [1, 3, 5]})
        self.known("rust", "[1, 2, 1 + 2]", [1, 2, 3])
        self.known("java", "new int[]{1, 2, 3}", [1, 2, 3])
        self.known("go", '[]string{"今日", "昨日"}', ["今日", "昨日"])
        for lang, text in (("javascript", "[1,,2]"), ("typescript", "{...labels}"),
                           ("javascript", "{__proto__: null}"), ("python", "{'a': 1, 'a': 2}"),
                           ("python", "[i for i in labels]"), ("rust", "[3; 10]"),
                           ("go", "[]int{3: 2}"), ("python", "f'page {1}'"),
                           ("javascript", r"'\n'"), ("java", "new byte[]{9}")):
            with self.subTest(language=lang, expression=text):
                self.unknown(lang, text)

    def test_budgets_and_syntax_errors(self):
        self.unknown("python", "[" + "1," * 33 + "]")
        self.unknown("python", "(" * 34 + "3" + ")" * 34)
        self.unknown("python", "'" + "x" * 1025 + "'")
        self.unknown("python", "'" + "x" * 17000 + "'")
        self.unknown("python", repr(["好" * 1024] * 3))
        self.unknown("python", repr([list(range(32))] * 10))
        broken = Parser(grammar("python")).parse(b"title = [0, 1").root_node
        self.assertFalse(scalar(broken, "python")["complete"])

    def test_literal_collection_lookups(self):
        self.known("python", "{'tabs': [1, 2]}['tabs'][-1]", 2)
        self.known("javascript", "({tabs: [1, 2]}).tabs.length", 2)
        self.known("typescript", "({tabs: [1, 2]})['tabs'][1]", 2)
        self.known("java", "new int[]{1, 2}[1]", 2)
        self.known("go", "[]int{1, 2}[1]", 2)
        self.known("rust", "[1, 2][1]", 2)
        self.unknown("python", "[1, 2][2]")
        self.unknown("javascript", "[1, 2][-1]")
        self.unknown("javascript", "({}).missing")
        self.unknown("javascript", "({get title() { return 42; }}).title")
