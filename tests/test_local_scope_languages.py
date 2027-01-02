"""Distinguish a shade used in one drawing arm from a function-wide use."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "local_scope"


def drawings():
    for ext, head, declaration in (
        ("java", "class Sheet { static int paint(int x) {", "int shade = 3;"),
        ("c", "int paint(int x) {", "int shade = 3;"),
        ("cpp", "int paint(int x) {", "int shade = 3;"),
        ("go", "package art\nfunc paint(x int) int {", "shade := 3"),
        ("rs", "fn paint(x: i32) -> i32 {", "let shade: i32 = 3;"),
        ("js", "function paint(x) {", "let shade = 3;"),
        *((ext, "function paint(x: number): number {", "let shade: number = 3;")
          for ext in ("ts", "tsx", "ets")),
    ):
        condition = "if x > 0" if ext in ("go", "rs") else "if (x > 0)"
        semi = "" if ext == "go" else ";"
        end = "} }" if ext == "java" else "}"
        for confined in (True, False):
            inside, outside = ("shade", "0") if confined else ("0", "shade")
            source = (f"{head}\n    {declaration}\n    {condition} {{ return {inside}{semi} }}\n"
                      f"    return {outside}{semi}\n{end}\n")
            yield "Sheet." + ext, source, declaration, confined


def observe(path, source, declaration, prop):
    target = declaration.encode()
    start = source.encode().index(target)
    options = dict(property=prop, selection="declaration")
    req = Request(path, start, start + len(target), FACT, options)
    return Inspector({path: source}).decide(req).answer["facts"][FACT]


class LocalScopeLanguages(TestCase):
    def test_declaration_and_explicit_inner_block(self):
        for path, source, declaration, confined in drawings():
            with self.subTest(path=path, confined=confined):
                fact = observe(path, source, declaration, "narrower")
                self.assertEqual(fact["comparison"], "present" if confined else "absent")
                self.assertEqual(fact["scopeStatus"], "narrower" if confined else "current")

    def test_python_checks_structural_confinement_only(self):
        for inside, outside, expected in (("shade", "0", "present"), ("0", "shade", "absent")):
            with self.subTest(expected=expected):
                source = ("def paint(x):\n    shade = 3\n    if x > 0:\n"
                          f"        return {inside}\n    return {outside}\n")
                fact = observe("sheet.py", source, "shade = 3", "confined")
                self.assertEqual(fact["comparison"], expected)
