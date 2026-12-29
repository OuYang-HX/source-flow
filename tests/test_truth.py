"""Local truth facts never infer that evaluation starts or finishes."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector
from jstring.review import review
from jstring.review_context import context_json


def query(ext, expression, prefix="flag = ", suffix="\n"):
    file = "Box." + ext
    view = Inspector({file: prefix + expression + suffix})
    a = len(prefix.encode())
    args = file, a, a + len(expression.encode())
    result = view.at(*args, facts="truth")["facts"]["truth"]
    if "evidence" in result:
        result["evidence"].clear()
    return view.at(*args, facts="truth")["facts"]["truth"]


class TruthTests(TestCase):
    def known(self, ext, expr, truth, conditional=False):
        fact = query(ext, expr)
        self.assertEqual(fact["complete"], True, fact)
        self.assertEqual(fact["verdict"], "always-true" if truth else "always-false")
        self.assertEqual(fact["assumptions"], ["normal evaluation"] if conditional else [])
        self.assertEqual(fact["reasons"], [])
        self.assertTrue(fact["evidence"])
        self.assertEqual(fact["byteOffset"], fact["evidence"][0]["byteOffset"])

    def unknown(self, ext, expr):
        fact = query(ext, expr)
        self.assertFalse(fact["complete"], fact)
        self.assertEqual(fact["verdict"], "unknown")
        self.assertTrue(fact["reasons"])

    def test_object_creation_and_default_evaluation(self):
        self.known("py", "lambda: 1 // 0", True)
        self.known("py", "lambda x=(2+3): 0", True)
        self.unknown("py", "lambda x=(1 // 0): 1")
        self.known("js", "() => false", True)
        self.known("ts", "function() {return 0}", True)

    def test_containers_and_demanded_items(self):
        for expr in ("{}", "[]", "()"):
            self.known("py", expr, False)
        for expr in ("{1,2}", "(0,)", "{'青': None}", "[[]]"):
            self.known("py", expr, True)
        for expr in ("[]", "{}", "[false]", "{a: null}"):
            self.known("js", expr, True)
        for expr in ("[1 / 0]", "{[]}", "{[]: 3}", "[*action()]"):
            self.unknown("py", expr)

    def test_discarded_value_still_requires_normal_completion(self):
        self.unknown("js", "(action(), 7)")
        self.unknown("js", "void (1n / 0n)")
        self.unknown("py", "[action()]")
        self.known("js", "(false, 0, 7)", True)
        self.known("js", "void 0", False)
        self.known("js", "0 ?? true", False)
        self.known("js", "null ?? 1", True)
        self.unknown("js", "undefined")

    def test_disabled_arms_are_not_evaluated(self):
        self.known("py", "1 > 2 > action()", False)
        self.known("py", "'' if [] else True", True)
        self.known("py", "False and (5 // 0)", False)
        self.known("jsx", "true || action()", True)
        self.known("ts", "false ? action() : 0", False)

    def test_uncertain_reads_require_an_explicit_assumption(self):
        self.known("py", "2 if choice else 4", True, True)
        self.known("ts", "opaque && false", False, True)
        self.known("js", "opaque || [0]", True, True)
        self.known("js", "typeof opaque", True, True)
        self.unknown("js", "(v ? true : 1) === true")
        self.unknown("py", "x and 2")
        self.unknown("ts", "a && b")
        self.unknown("js", "unknown() || 1")

    def test_independent_of_enclosing_flow(self):
        fact = query("py", "8 < 10", prefix="if False:\n    flag = ")
        self.assertEqual(fact["verdict"], "always-true")
        self.assertNotIn("counts", fact)
        self.assertNotIn("inputs", fact)

    def test_review_context_does_not_export_the_constant(self):
        text = "openName || '画布'"
        b = len(text.encode())
        row = {"file": "Panel.js", "ruleId": "layout", "text": text,
               "range": {"byteOffset": {"start": 0, "end": b}},
               "metaVariables": {"single": {"EXPR": {"text": text,
                    "range": {"byteOffset": {"start": 0, "end": b}}}}}}
        report = review(None, {"Panel.js": text.encode()}, [row], captures="EXPR", facts="truth")
        self.assertNotIn("verdict", report["items"][0]["after"]["facts"]["truth"])
        payload = context_json(report).decode()
        self.assertNotIn("画布", payload)
        self.assertNotIn("openName", payload)
        self.assertIn("normal evaluation", payload)
        json.loads(payload)

    def test_hard_limits_and_unsupported_language(self):
        with patch("jstring.truth._MAX_STEPS", 1):
            self.unknown("py", "not True")
        with patch("jstring.truth._MAX_EVIDENCE", 1):
            self.unknown("py", "x or 1")
        self.unknown("py", "(" * 40 + "1" + ")" * 40)
        fact = query("java", "true", "class T { boolean flag = ", "; }")
        self.assertFalse(fact["complete"])
