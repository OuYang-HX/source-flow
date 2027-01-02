"""Check whether a drawing marker's integer result reaches a decision."""

from unittest import TestCase

from jstring import Inspector, Request


CALL = "marker(x)"
FACT = "result_use"
OPTIONS = {"property": "unchecked"}


def drawings():
    # Each fragment supplies one ordinary procedure and its local integer syntax.
    for ext, head, decl, check, tail in (
        ("py", "def draw(x):", "{} = ", "if alias < 0:\n        return", ""),
        ("java", "class Sheet { static void draw(int x) {", "int {} = ",
         "if (alias < 0) { return; }", "} }"),
        ("c", "void draw(int x) {", "int {} = ", "if (alias < 0) { return; }", "}"),
        ("cpp", "void draw(int x) {", "int {} = ", "if (alias < 0) { return; }", "}"),
        ("go", "package sheet\nfunc draw(x int) {", "{} := ", "if alias < 0 { return }", "}"),
        ("rs", "fn draw(x: i32) {", "let mut {} = ", "if alias < 0 { return; }", "}"),
        ("js", "function draw(x) {", "let {} = ", "if (alias < 0) { return; }", "}"),
        *((ext, "function draw(x: number): void {", "let {}: number = ",
           "if (alias < 0) { return; }", "}") for ext in ("ts", "tsx", "ets")),
    ):
        end = "" if ext in ("py", "go") else ";"
        copies = [decl.format("tone") + CALL + end, decl.format("alias") + "tone" + end]
        for case, statements, expected in (
            ("discard", [CALL + end], "present"),
            ("check-copy", [*copies, check], "absent"),
            # The condition reads a new value after both copies have been lost.
            ("overwrite", [*copies, "tone = 0" + end, "alias = 1" + end, check], "present"),
            ("opaque", [*copies, "blend(alias)" + end], "unknown"),
        ):
            src = head + "\n    " + "\n    ".join(statements) + "\n" + tail + "\n"
            yield "Sheet." + ext, case, src, expected


class ResultUseLanguages(TestCase):
    def check(self, path, source, expected):
        start = source.encode().index(CALL.encode())
        request = Request(path, start, start + len(CALL), FACT, OPTIONS)
        fact = Inspector({path: source}).decide(request).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], expected, fact.get("reasons"))

    def test_drawing_result_in_ten_languages(self):
        for path, case, src, expected in drawings():
            with self.subTest(path=path, case=case):
                self.check(path, src, expected)

    def test_direct_check_in_branch_condition(self):
        src = "class Sheet { static void draw(int x) { if (marker(x) < 0) { return; } } }"
        self.check("Sheet.java", src, "absent")
