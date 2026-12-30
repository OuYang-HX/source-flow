"""Expression-only Java decisions must not assume that a statement runs."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.decision_errors import is_strict
from jstring.java_truth import _Closed

FILE = "Paper.java"
MODEL = {"model": "java32"}


def page(term, before=""):
    header = "class Paper {boolean hue(int n, boolean dark) {" + before + "return "
    data = (header + term + ";}}").encode()
    position = len(header.encode())
    return data, Request(FILE, position, position+len(term.encode()), "truth", MODEL)


def query(expr, before=""):
    data, request = page(expr, before)
    return Inspector({FILE: data}).decide(request)


def result(r):
    return r.answer["facts"]["truth"]


class ClosedJavaTruth(TestCase):
    def exact(self, term, expected, path=""):
        d = query(term, path)
        self.assertEqual(d.reason, Reason.SOLVED, d.diagnostics)
        proof = result(d)
        self.assertEqual(proof["verdict"], "always-true" if expected else "always-false")
        self.assertTrue(proof["complete"] and proof["assumptions"])
        self.assertEqual(proof["domain"], "closed-java32")
        self.assertGreater(proof["steps"], 0)
        self.assertEqual(proof["status"], d.reason.value)
        self.assertEqual(proof["reasons"], [])

    def test_no_cfg_or_member_requirement(self):
        with patch.object(Inspector, "_ensure_flow", side_effect=AssertionError("built flow")):
            self.exact("1 < 2", True, "while (dark) { if (n>10) break; n++; }")
            self.exact("false", False, "if (n > 0) return true; ")
            data, req = page("true")
            self.assertEqual(query("true").reason, Reason.SOLVED)
            self.assertNotEqual(Inspector({FILE: data}).decide(replace(req, fact="value", contract=MODEL)).reason,
                                Reason.SOLVED)

    def test_int32_and_masked_shifts(self):
        for expression, expected in (("2147483647 + 1 < 0", True), ("1 << 32 == 1", True),
                                     ("1 << -1 == 0x80000000", True), ("-1 >>> 31 == 1", True),
                                     ("-2147483648 / -1 < 0", True), ("-8 % 3 == 1", False),
                                     ("~0xf == -16", True), ("-17 / 2 == -9", False),
                                     ("true ^ true", False), ("!false && (2 & 3) == 2", True)):
            with self.subTest(term=expression):
                self.exact(expression, expected)

    def test_short_circuit_and_unvisited_branches(self):
        self.exact("true || 17 / 0 == 3", True)
        self.exact("false && 17 % 0 == 2", False)
        self.exact("true ? false : 2 / 0 > 1", False)
        self.exact('(false ? null : "x").length() == 1', True)
        for term in ("false || 17 / 0 == 3", "true && 3 % 0 == 2", '(true ? null : "x").isEmpty()'):
            with self.subTest(term=term):
                self.assertEqual(query(term).reason, Reason.UNSUPPORTED)

    def test_utf16_and_scalar_concatenation(self):
        self.exact('"紫🟣".length() == 3', True)
        self.exact('"".isEmpty()', True)
        self.exact('("p"+false+(-5)).length() == 8', True)
        self.exact('("p"+(1+2)).length() == 3', False)
        self.exact('("p"+null).length() == 5', True)
        self.exact(r'"\123\77".length() == 2', True)
        proof = result(query('"彩色".length() == 2'))
        self.assertEqual(len(proof["evidence"]), 1)
        self.assertNotIn("彩色", str(proof))

    def test_closed_shape_validated_even_in_skipped_arms(self):
        for term in ("dark", "n == 3", "false && n==1", "false && pick()", "true || this.word",
                     "1L > 0L", "true ? 1 == 1 : 1.0 < 2.0", '"x" == "x"', "1", "null",
                     "0x100000000 == 7", '"abc".indexOf("a") >= 0', '"ab".isEmpty(1)',
                     'new String("hi").length()==2', "((Integer)3) == 3"):
            with self.subTest(term=term):
                d = query(term)
                self.assertEqual(d.reason, Reason.UNSUPPORTED)
                fact = result(d)
                self.assertFalse(fact["complete"] or fact["evidence"])
                self.assertEqual((fact["verdict"], fact["status"]), ("unknown", "unsupported"))
                self.assertTrue(d.diagnostics)

    def test_unicode_preprocessing_and_limits(self):
        self.assertEqual(query("true", r"/*\u0031*/").reason, Reason.UNSUPPORTED)
        for term in ("(" * 28 + "true" + ")" * 28, '"' + "t"*1030 + '".isEmpty()'):
            self.assertEqual(query(term).reason, Reason.EXHAUSTED)
        self.assertEqual(query("true", " " * 262145).reason, Reason.EXHAUSTED)

    def test_contract_does_not_change_legacy_truth(self):
        source, original = page('"彩".length()==1')
        view = Inspector({FILE: source})
        old = replace(original, contract=None)
        baseline = view.decide(old)
        self.assertNotEqual(baseline.reason, Reason.SOLVED)
        for options in ({}, {"model": False}, {"model": "java64"}, dict(MODEL, candidates=[])):
            bad = replace(original, contract=options)
            a, b, c, d = view.decide_many([original, bad, old, original])
            self.assertEqual(b.reason, Reason.INVALID_INPUT)
            self.assertEqual(a, d)
            self.assertEqual(c, baseline)
            result(a)["evidence"].clear()
            self.assertTrue(result(d)["evidence"])
        js = Request("f.js", 0, 4, "truth", MODEL)
        self.assertEqual(Inspector({"f.js": "true"}).decide(js).reason, Reason.UNSUPPORTED)

    def test_cannot_hide_unexpected_failure(self):
        issue = ValueError("interpreter fault")
        with patch.object(_Closed, "solve", side_effect=issue):
            with self.assertRaises(ValueError) as captured:
                query("true")
        self.assertIs(captured.exception, issue)
        self.assertFalse(is_strict())
