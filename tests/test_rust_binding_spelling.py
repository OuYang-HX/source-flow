"""NFC equality for Rust names, preserving the original byte ranges."""
from unittest import TestCase

from jstring import Reason
from tests.test_local_components import query, rows, span


class RustNameBindingTests(TestCase):
    def test_parameter_not_hidden_by_a_different_spelling(self):
        for first, second in (("toneK", "toneK"), ("toneK", "toneK"), ("r#toneK", "toneK")):
            with self.subTest(first=first, second=second):
                src = f"fn paint(n:i32)->i32 {{let {first}=1;let {second}=n;toneK}}"
                answer = query(src, "rs", word="toneK")
                self.assertEqual(answer.reason, Reason.UNSUPPORTED)
                part = rows(answer)
                self.assertEqual((part["complete"], part["comparison"], part["nodes"]), (False, "unknown", []))
                self.assertTrue(part["reasons"])

    def test_single_local_uses_its_normalized_name(self):
        for decl, use in (("toneK", "toneK"), ("toneK", "toneK"), ("r#toneK", "toneK"),
                          ("café", "cafe\u0301"), ("cafe\u0301", "café")):
            with self.subTest(decl=decl, use=use):
                src = f"fn paint(n:i32)->i32 {{let {decl}=n;{use}}}"
                answer = query(src, "rs", word=use)
                self.assertEqual(answer.reason, Reason.SOLVED, answer.diagnostics)
                part = rows(answer)
                self.assertEqual(part["comparison"], "parameter-component")
                self.assertEqual(span(src, part["nodes"][0]["site"]), use)
                self.assertEqual([span(src, n["site"]) for n in part["nodes"] if n["kind"] == "parameter"], ["n"])

    def test_no_compatibility_normalization(self):
        src = "fn paint(n:i32)->i32 {let toneK=1;let toneＫ=n;toneK}"
        answer = query(src, "rs", word="toneK")
        self.assertEqual(answer.reason, Reason.SOLVED)
        self.assertEqual(rows(answer)["comparison"], "literal-only")

    def test_same_letter_in_ecmascript_is_distinct(self):
        src = "function paint(n){let toneK=1;let toneK=n;return toneK;}"
        answer = query(src, "js", word="toneK")
        self.assertEqual(answer.reason, Reason.SOLVED)
        self.assertEqual(rows(answer)["comparison"], "literal-only")
