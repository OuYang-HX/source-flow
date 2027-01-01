"""Static syntax fixtures for native drawing labels. No compilation or execution."""

from unittest import TestCase

from tree_sitter import Parser

from jstring.decision_errors import Exhausted, Unsupported
from jstring.languages import grammar
from jstring.native_text_plan import plan


def _nodes(lang, source, selected):
    data = source.encode()
    root = Parser(grammar(lang)).parse(data).root_node
    function = next(c for c in root.named_children if c.type in {"function_definition", "function_item"})
    start = data.rindex(selected.encode())
    argument = root.descendant_for_byte_range(start, start + len(selected.encode()))
    return root, function, argument, lang


def _draw(lang, params, lines):
    if lang == "rust":
        return "fn stroke(" + params + ") { " + lines + " }"
    return "void stroke(" + params + ") { " + lines + " }"


class NativeTextPlanTest(TestCase):
    def test_c_and_cpp_bindings(self):
        for lang, boolean in (("c", "_Bool"), ("cpp", "bool")):
            for prototype in ("", "void hang(const char *);", "void hang(const char *label);"):
                with self.subTest(lang=lang, prototype=prototype):
                    source = prototype + _draw(lang, f"{boolean} day, {boolean} bright",
                        'const char *sky = "蓝"; const char *const rim = day ? sky : "灰"; '
                        'hang(bright ? sky : rim);')
                    names, bindings = plan(*_nodes(lang, source, "bright ? sky : rim"))
                    self.assertEqual(tuple(n.text for n in names), (b"day", b"bright"))
                    self.assertEqual(tuple((k.text, v.text.decode()) for k, v in bindings),
                                     ((b"sky", '"蓝"'), (b"rim", 'day ? sky : "灰"')))

    def test_rust_bindings(self):
        source = _draw("rust", "day: bool", 'let sky = "蓝"; let rim: &str = if day { sky } '
                                           'else { "灰" }; hang(rim);')
        names, bindings = plan(*_nodes("rust", source, "rim"))
        self.assertEqual(tuple(n.text for n in names), (b"day",))
        self.assertEqual(tuple((k.text, v.type) for k, v in bindings),
                         ((b"sky", "string_literal"), (b"rim", "if_expression")))

    def test_bare_literal_and_exact_argument(self):
        for lang in ("c", "cpp", "rust"):
            source = _draw(lang, "", 'hang("blue");')
            self.assertEqual(plan(*_nodes(lang, source, '"blue"')), ((), ()))
            nested = _draw(lang, "", 'hang(("blue"));')
            self.assertRaises(Unsupported, plan, *_nodes(lang, nested, '"blue"'))
            self.assertRaises(Unsupported, plan, *_nodes(lang, source, 'hang("blue")'))
            root, function, argument, _ = _nodes(lang, source, '"blue"')
            other = _nodes(lang, source, '"blue"')[2]
            self.assertRaises(Unsupported, plan, root, function, other, lang)

    def test_wrong_c_declarations_and_preprocessing(self):
        for lang in ("c", "cpp"):
            base = _draw(lang, "", 'const char *s = "red"; hang(s);')
            for source in (
                "void hang(char *);" + base, "void other(const char *);" + base,
                "void hang(const char *, int);" + base, "int hang(const char *);" + base,
                "#define PALETTE 3\n" + base,
                base.replace("red", "re" + chr(92) + "\nd"),
                base.replace("const char", "volatile const char"),
                base.replace("const char", "char"), base.replace("*s", "**s"),
                base.replace("*s", "*volatile s"), base.replace("*s", "*s, *t"),
                base.replace("stroke()", "stroke(int day)"),
                base.replace("hang(s)", "s = \"blue\"; hang(s)"),
                base.replace("hang(s)", "brush.hang(s)"),
                base.replace("hang(s)", "hang(1, s)"),
                base.replace("hang(s)", "hang(s); return"),
            ):
                with self.subTest(lang=lang, source=source):
                    self.assertRaises(Unsupported, plan, *_nodes(lang, source, "s"))

    def test_rust_modifiers_and_shadowing(self):
        base = _draw("rust", "day: bool", 'let s = "red"; hang(s);')
        for source in (
            "#[inline]\n" + base, "pub " + base, "async " + base,
            base.replace("stroke(", "stroke<T>("), base.replace("day:", "mut day:"),
            base.replace("let s", "let mut s"), base.replace("let s", "let s: &mut str"),
            base.replace("let s", "let s: String"), base.replace("bool", "i32"),
            base.replace("hang(s)", "hang::<Ink>(s)"), base.replace("hang(s)", "studio::hang(s)"),
            base.replace("hang(s)", "let s = s; hang(s)"),
            base.replace("hang(s)", "let hang = s; hang(s)"),
            base.replace("day:", "hang:"), base.replace("day:", "s:"),
            base.replace("hang(s);", "hang(s)"),
        ):
            with self.subTest(source=source):
                self.assertRaises(Unsupported, plan, *_nodes("rust", source, "s"))

    def test_limits(self):
        for lang, boolean in (("c", "_Bool"), ("cpp", "bool"), ("rust", "bool")):
            def lesson(params, count):
                names = ", ".join(f"v{i}: bool" if lang == "rust" else f"{boolean} v{i}"
                                  for i in range(params))
                kind = "let " if lang == "rust" else "const char *"
                lines = "".join(f'{kind}t{i} = "ink"; ' for i in range(count))
                return _nodes(lang, _draw(lang, names, lines + "hang(t0);"), "t0")

            names, bindings = plan(*lesson(8, 32))
            self.assertEqual((len(names), len(bindings)), (8, 32))
            self.assertRaises(Exhausted, plan, *lesson(9, 1))
            self.assertRaises(Exhausted, plan, *lesson(1, 33))
