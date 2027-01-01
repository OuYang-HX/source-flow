"""Direct Java, Python, Go, C-family and Rust syntax checks for drawing guards."""

from unittest import TestCase

from tree_sitter import Parser

from jstring.event_order import _Unknown
from jstring.handle_guards import split
from jstring.handle_syntax import _DECL
from jstring.languages import grammar
from jstring.model import children


_PARAMS = (b"ink", b"edge")
_HEADS = {
    "java": "class Pad { static void paint(int ink, int edge) {",
    "go": "package art\nfunc paint(ink int, edge int) {",
    "rust": "fn paint(ink: i32, edge: i32) {",
    "c": "void paint(int ink, int edge) {",
    "cpp": "void paint(int ink, int edge) {",
    "javascript": "function paint(ink, edge) {",
    "python": "def paint(ink, edge):",
    **dict.fromkeys(("typescript", "tsx", "arkts"), "function paint(ink: number, edge: number): void {"),
}


def _first(lang, body):
    end = "" if lang == "python" else "}}" if lang == "java" else "}"
    source = _HEADS[lang] + "\n    " + body.replace("\n", "\n    ") + "\n" + end
    root = Parser(grammar(lang)).parse(source.encode()).root_node
    if root.has_error:
        raise AssertionError(source)
    fn = children(root)[-1]
    if lang == "java":
        fn, = children(fn.child_by_field_name("body"))
    body = fn.child_by_field_name("body")
    if lang == "go":
        body, = children(body)
    return children(body)[0]


def _branch(lang, test, otherwise=True):
    if lang == "python":
        body = f"if {test}:\n    mark(ink)\n    mark(edge)"
        return body + ("\nelse:\n    wash(edge)" if otherwise else "")
    if lang not in {"go", "rust"}:
        test = f"({test})"
    body = f"if {test} {{ mark(ink); mark(edge); }}"
    return body + (" else { wash(edge); }" if otherwise else "")


class HandleGuardsTest(TestCase):
    def test_ten_languages_and_order(self):
        self.assertEqual(_HEADS.keys(), _DECL.keys())
        for lang in _HEADS:
            with self.subTest(lang=lang):
                node = _first(lang, _branch(lang, "((0) != (edge))"))
                index, equal, yes, no = split(node, lang, _PARAMS)
                self.assertEqual(index, 1)
                self.assertIs(equal, False)
                self.assertIsInstance(yes, tuple)
                self.assertIsInstance(no, tuple)
                self.assertEqual([s.text.rstrip(b";") for s in yes + no],
                                 [b"mark(ink)", b"mark(edge)", b"wash(edge)"])
                self.assertIsNone(split(yes[0], lang, _PARAMS))
                node = _first(lang, _branch(lang, "ink == 0", False))
                index, equal, yes, no = split(node, lang, _PARAMS)
                self.assertEqual((index, equal, len(yes), no), (0, True, 2, ()))

    def test_strict_ecma_and_nested_rust(self):
        for lang in ("javascript", "typescript", "tsx", "arkts"):
            for op, expected in (("===", True), ("!==", False)):
                with self.subTest(lang=lang, op=op):
                    stmt = _first(lang, _branch(lang, f"ink {op} 0"))
                    self.assertIs(split(stmt, lang, _PARAMS)[1], expected)
        stmt = _first("rust", "if ink != 0 { if edge == 0 { mark(ink); } }")
        _, _, yes, _ = split(stmt, "rust", _PARAMS)
        self.assertEqual(split(yes[0], "rust", _PARAMS)[:2], (1, True))

    def test_reject_extra_parts_and_unbraced_arms(self):
        for lang, body in (
            ("go", "if shade := mix(); ink == 0 { mark(ink) }"),
            ("cpp", "if (int shade = mix(); ink == 0) { mark(ink); }"),
            ("cpp", "if constexpr (ink == 0) { mark(ink); }"),
            ("c", "if (ink == 0) mark(ink);"),
            ("java", "if (ink == 0) {} else mark(edge);"),
            ("javascript", "if (ink == 0) {} else if (edge != 0) {}"),
            ("rust", "if ink == 0 {} else if edge != 0 {}"),
            ("python", "if ink == 0:\n    mark(ink)\nelif edge != 0:\n    wash(edge)"),
            ("python", "if ink == 0: mark(ink)"),
            ("python", "if ink == 0:\n    mark(ink)\nelse: wash(edge)"),
        ):
            with self.subTest(lang=lang, body=body), self.assertRaises(_Unknown):
                split(_first(lang, body), lang, _PARAMS)

    def test_reject_nonformal_comparisons(self):
        for expr in ("ink == 1", "ink == edge", "tone == 0", "ink + edge == 0",
                     "mix(ink) == 0", "ink == 0 == edge", "ink > 0", "ink == 0.0"):
            with self.subTest(expr=expr), self.assertRaises(_Unknown):
                split(_first("python", _branch("python", expr)), "python", _PARAMS)
        with self.assertRaises(_Unknown):
            split(_first("java", _branch("java", "ink == 0")), "java", (b"ink", b"ink"))
