"""Follow one local shade definition up to its first read or overwrite."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "definition_use"
OPTIONS = {"property": "unused"}


def drawings():
    for ext, head, decl, early, end in (
        ("py", "def shade(x):", "tone", "if x == 0:\n        return 0", ""),
        ("go", "package art\nfunc shade(x int) int {", "var tone int",
         "if x == 0 { return 0 }", "}"),
        ("rs", "fn shade(x: i32) -> i32 {", "let mut tone",
         "if x == 0 { return 0; }", "}"),
        ("java", "class Sheet { static int shade(int x) {", "int tone",
         "if (x == 0) { return 0; }", "} }"),
        ("c", "int shade(int x) {", "int tone", "if (x == 0) { return 0; }", "}"),
        ("cpp", "int shade(int x) {", "int tone", "if (x == 0) { return 0; }", "}"),
        ("js", "function shade(x) {", "let tone", "if (x === 0) { return 0; }", "}"),
        *((ext, "function shade(x: number): number {", "let tone: number",
           "if (x === 0) { return 0; }", "}") for ext in ("ts", "tsx", "ets")),
    ):
        semi = "" if ext in ("py", "go") else ";"
        for case, later, middle, usage, comparison in (
            ("overwrite", False, ["tone = 3" + semi], "never", "present"),
            ("read", True, [], "must", "absent"),
            ("early-return", True, [early], "may", "absent"),
            ("opaque", False, ["blend()" + semi], None, "unknown"),
        ):
            prefix = head + "\n    "
            if later:
                prefix += decl + " = 1" + semi + "\n    "
            target = ("tone" if later else decl) + " = x" + semi
            start = len(prefix.encode()) + target.encode().index(b"tone")
            body = "\n    ".join([target, *middle, "return tone" + semi])
            yield "Sheet." + ext, case, prefix + body + "\n" + end + "\n", start, usage, comparison


class DefinitionUseLanguages(TestCase):
    def test_selected_definition_before_the_final_shade(self):
        for path, case, source, start, usage, comparison in drawings():
            with self.subTest(path=path, case=case):
                request = Request(path, start, start + len(b"tone"), FACT, OPTIONS)
                fact = Inspector({path: source}).decide(request).answer["facts"][FACT]
                self.assertEqual(fact["comparison"], comparison, fact.get("reasons"))
                if usage is not None:
                    self.assertEqual(fact["usage"], usage)
