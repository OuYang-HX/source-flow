"""Independent native drawing expressions and finite row checks."""

import unittest

from tree_sitter import Parser

from jstring.decision_errors import Exhausted, Unsupported
from jstring.languages import grammar
from jstring.model import children
from jstring.native_text_values import evaluate


_LANGS = ("c", "cpp", "rust")


def _drawing(lang, expression, flags=(), locals_=()):
    if lang == "rust":
        params = ", ".join(f"{flag}: bool" for flag in flags)
        head = f"fn sketch({params})"
        writes = "".join(f"let {name} = {value};" for name, value in locals_)
    else:
        params = ", ".join(f"bool {flag}" for flag in flags)
        head = f"void sketch({params})"
        writes = "".join(f"const char *{name} = {value};" for name, value in locals_)
    data = (head + " { " + writes + "draw(" + expression + "); }").encode()
    root = Parser(grammar(lang)).parse(data).root_node
    if root.has_error:
        raise AssertionError(root)

    def token(name):
        start = data.index(name.encode())
        return root.named_descendant_for_byte_range(start, start + len(name.encode()))

    formals = [token(name) for name in flags]
    body = children(root)[0].child_by_field_name("body")
    *decls, tail = children(body)
    bindings = []
    for decl, (name, _) in zip(decls, locals_, strict=True):
        init = decl if lang == "rust" else decl.child_by_field_name("declarator")
        bindings.append((token(name), init.child_by_field_name("value")))
    call, = children(tail)
    arg, = children(call.child_by_field_name("arguments"))
    return evaluate(lang, formals, bindings, arg)


def _choice(lang, test, yes, no):
    if lang == "rust":
        return f"if {test} {{ {yes} }} else {{ {no} }}"
    return f"{test} ? {yes} : {no}"


class NativeTextValuesTest(unittest.TestCase):
    def test_masks_and_local_correlation(self):
        for lang in _LANGS:
            with self.subTest(lang=lang):
                mix = _choice(lang, "red", '"赤"', '"蓝"')
                test = "!(red && cool) || pale"
                selected = _choice(lang, test, "tray", '"白"')
                values, evidence, steps = _drawing(
                    lang, selected, ("red", "cool", "pale"), (("tone", mix), ("tray", "tone")))
                expected = {}
                for row in range(8):
                    red, cool, pale = (bool(row & (1 << i)) for i in range(3))
                    shade = ("赤" if red else "蓝") if not (red and cool) or pale else "白"
                    expected[shade] = expected.get(shade, 0) | (1 << row)
                self.assertEqual(values, expected)
                self.assertTrue(0 < steps <= 32768)
                self.assertIsInstance(evidence, tuple)
                self.assertEqual([role for role, _ in evidence].count("choice"), 2)
                self.assertLessEqual({role for role, _ in evidence},
                                     {"Boolean parameter", "local write", "choice", "text literal"})

    def test_columns_and_coalescing(self):
        flags = tuple(f"flag{i}" for i in range(8))
        for lang in _LANGS:
            for expr, expected in (
                ('""', {"": 1}),
                ('"🎨"', {"🎨": 1}),
            ):
                self.assertEqual(_drawing(lang, expr)[0], expected)
            expr = _choice(lang, "flag7", '"ink"', '"wash"')
            half = (1 << 128) - 1
            self.assertEqual(_drawing(lang, expr, flags)[0], {"ink": half << 128, "wash": half})
            same = _choice(lang, "flag0", '"ink"', '"ink"')
            self.assertEqual(_drawing(lang, same, flags)[0], {"ink": (1 << 256) - 1})

    def test_adjacent_and_length(self):
        for lang in ("c", "cpp"):
            self.assertEqual(_drawing(lang, '"红" /* brush */ "色"')[0], {"红色": 1})
            with self.assertRaises(Exhausted):
                _drawing(lang, '"' + "红" * 1024 + '" "色"')
        for lang in _LANGS:
            shade = "🎨" * 1024
            self.assertEqual(_drawing(lang, '"' + shade + '"')[0], {shade: 1})
            with self.assertRaises(Exhausted):
                _drawing(lang, '"' + shade + '色"')

    def test_unsupported_including_dead_arms(self):
        for lang in _LANGS:
            for expr in (
                "borrow()", "flag", "unbound", '7', r'"red\n"',
                _choice(lang, "flag || !flag", '"blue"', "borrow()"),
                _choice(lang, "flag && borrow()", '"blue"', '"red"'),
                _choice(lang, "flag == flag", '"blue"', '"red"'),
            ):
                with self.subTest(lang=lang, expr=expr), self.assertRaises(Unsupported):
                    _drawing(lang, expr, ("flag",))
        for lang, expr in (
            ("rust", 'if flag { "red" }'),
            ("rust", 'if flag { "red"; } else { "blue" }'),
            ("rust", 'if flag { mix(); "red" } else { "blue" }'),
            ("rust", 'r"red"'),
            ("cpp", 'L"red"'),
            ("c", 'flag ? "red" : (flag = 1, "blue")'),
        ):
            with self.subTest(lang=lang, expr=expr), self.assertRaises(Unsupported):
                _drawing(lang, expr, ("flag",))

    def test_work_depth_evidence_and_expansion(self):
        many = "flag"
        for _ in range(12):
            many = f"({many} && {many})"
        with self.assertRaises(Exhausted):
            _drawing("c", _choice("c", many, '"ink"', '"wash"'), ("flag",))
        with self.assertRaises(Exhausted):
            _drawing("rust", "(" * 33 + '"ink"' + ")" * 33)
        self.assertEqual(len(_drawing("cpp", " ".join(['"ink"'] * 95))[1]), 95)
        with self.assertRaises(Exhausted):
            _drawing("cpp", " ".join(['"ink"'] * 96))
        with self.assertRaises(Exhausted):
            _drawing("c", '"ink"', tuple(f"flag{i}" for i in range(9)))
        with self.assertRaises(Exhausted):
            _drawing("rust", '"ink"', locals_=tuple((f"shade{i}", '"red"') for i in range(33)))
        first = _choice("c", "flag", '"' + "a" * 1024 + '"', '"' + "b" * 1024 + '"')
        copies = [("shade0", first)] + [(f"shade{i}", f"shade{i - 1}") for i in range(1, 32)]
        self.assertEqual(len(_drawing("c", "shade30", ("flag",), copies[:-1])[0]), 2)
        with self.assertRaises(Exhausted):
            _drawing("c", "shade31", ("flag",), copies)
