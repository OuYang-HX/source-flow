"""A written literal is a structural leaf even beyond portable value limits."""
from unittest import TestCase

from jstring import Reason
from tests.test_scalar_components import answer, rows, span


class StructuralLiterals(TestCase):
    def test_preserve_exact_token_across_reference(self):
        for raw, kind in [("false", "boolean"), ("32768", "integer"), ("0x1FFFF", "integer"),
                          ("-76543", "integer"), ("0100000", "integer"), ("0b10101", "integer")]:
            with self.subTest(raw=raw):
                source = "int tile(int n) { int &r=n; r=" + raw + "; return mark(n); }"
                graph = rows(answer(source, "n"))
                self.assertTrue(graph["complete"])
                self.assertEqual(graph["comparison"], "literal-only")
                literal, = (r for r in graph["nodes"] if r["kind"] == "literal")
                self.assertEqual((literal["literalKind"], span(source, literal["site"])), (kind, raw))
                self.assertNotIn("value", literal)

    def test_retains_lexical_restrictions(self):
        for raw in ("100000ULL", "5.75", "9_custom"):
            source = "int tile(int n) { int &r=n; r=" + raw + "; return mark(n); }"
            with self.subTest(raw=raw):
                self.assertEqual(answer(source, "n").reason, Reason.UNSUPPORTED)
