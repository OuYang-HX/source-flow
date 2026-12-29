"""Script-level branches under the same limits as ordinary function guards."""
import unittest

from jstring import Inspector
from tests.test_quality_advanced import _screen


def script(language, condition, prefix=""):
    if language == "py":
        selected, suffix = condition, ": pass\n"
    else:
        selected, suffix = "(" + condition + ")", " {}\n"
    pre = prefix + "if "
    file = "page." + language
    view = Inspector({file: pre + selected + suffix})
    key = (file, len(pre.encode()), len((pre + selected).encode()))
    return view.at(*key, facts="guards")["facts"]["guards"]


class ScriptTests(unittest.TestCase):
    def assert_proven(self, result, expected):
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["verdict"], "always-true" if expected else "always-false")
        self.assertEqual(result["inputs"], 1)
        self.assertEqual(result["counts"], {"true": int(expected), "false": int(not expected), "excluded": 0})
        self.assertEqual(result["assumptions"], [])

    def assert_open(self, result):
        self.assertFalse(result["complete"], result)
        self.assertTrue(result["reasons"])
        self.assertEqual(result["verdict"], "unknown")
        self.assertNotIn("counts", result)

    def test_primitives_without_global_bindings(self):
        for lang in ("js", "ts", "tsx", "ets"):
            for token, expected in [
                ("void 0", False), ("null ?? 7", True), ("0 ?? true", False),
                ("typeof (0.25+1.5) === 'number'", True), ("typeof [] === 'object'", True),
                ("null == void 1", True), ("null === void 1", False), ("'东' + '西' === '东西'", True),
                ("(true && '') || ![]", False), ("'2' === 2", False), ("1 !== true", True),
                ("false && missing", False), ("[]", True), ("({})", True), ("'' ?? 1", False),
            ]:
                with self.subTest(lang=lang, token=token):
                    self.assert_proven(script(lang, token), expected)

    def test_python_literals_are_not_js_objects(self):
        for token, expected in [("{}", False), ("None is None", True), ("None is not 3", True),
                                ("[False]", True), ("()", False), ("[1,2] and ''", False),
                                ("[] or (None,)", True), ("{'grid': None}", True),
                                ("False and missing", False), ("2 == '2'", False)]:
            with self.subTest(token=token):
                self.assert_proven(script("py", token), expected)

    def test_object_comparison_and_unknown_evaluation_are_not_modelled(self):
        for lang, expressions in [
            ("js", ("[] === []", "void missing", "void side()", "({[key]: 1})", "[...missing]",
                    "a || true", "({x: missing})", "1n === 1", "typeof unknownCall() === 'number'")),
            ("py", ("[missing]", "{f'{missing}': 1}", "(missing,)", "{'k': missing}", "[] == []",
                    "3 / 0", "None < 3", "[*missing]", "1 if missing else 1"))]:
            for term in expressions:
                with self.subTest(lang=lang, term=term):
                    self.assert_open(script(lang, term))

    def test_initializer_and_order(self):
        self.assert_proven(script("js", "x", "let x;"), False)
        self.assert_proven(script("js", "x === 3", "let x = 1; x += 2;"), True)
        self.assert_open(script("js", "x", "var x;"))
        self.assert_open(script("js", "x", "const x = 1; x = 2;"))
        self.assert_open(script("js", "x", "const x = 1; x++;"))
        self.assert_open(script("py", "x", "x=[]; alias=x; alias.append(1)\n"))
        self.assert_open(script("js", "x", "let x=[]; let alias=x; alias.push(1);"))

    def test_standard_globals_are_an_explicit_assumption(self):
        result = script("js", "undefined === void 0")
        self.assertTrue(result["complete"])
        self.assertEqual(result["assumptions"], ["standard ECMAScript global environment"])
        for prefix in ("let undefined = 3;", r"let \u0075ndefined = true;", "returnValue();"):
            self.assert_open(script("js", "undefined === void 0", prefix))
        report = _screen("js", b"if (undefined === void 0) {}", b"(undefined === void 0)", "guards")
        item, = report["items"]
        self.assertTrue(item["needsReview"])
        self.assertIn("after-guards-conditional-domain", item["reasons"])
