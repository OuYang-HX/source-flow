"""A saved brush size can outlive the local that first held it."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "expression_reuse"
OPTIONS = dict(property="available", model="integers")


def drawings():
    for ext, head, decl, end in (
        ("py", "def size(x, y):", "{} = ", ""),
        ("go", "package art\nfunc size(x int, y int) int {", "{} := ", "}"),
        ("rs", "fn size(x: i32, y: i32) -> i32 {", "let mut {} = ", "}"),
        ("java", "class Sheet { static int size(int x, int y) {", "int {} = ", "} }"),
        ("c", "int size(int x, int y) {", "int {} = ", "}"),
        ("cpp", "int size(int x, int y) {", "int {} = ", "}"),
        ("js", "function size(x, y) {", "let {} = ", "}"),
        *((ext, "function size(x: number, y: number): number {", "let {}: number = ", "}")
          for ext in ("ts", "tsx", "ets")),
    ):
        semi = "" if ext in ("py", "go") else ";"
        if ext == "py":
            branch = "if x == 0:\n        copy = 3"
        elif ext in ("go", "rs"):
            branch = "if x == 0 { copy = 3" + semi + " }"
        else:
            branch = "if (x == 0) { copy = 3; }"
        for op, coverage in (("+", "all"), ("*", "all"), ("+", "partial"), ("-", "none")):
            lines = [decl.format("cached") + f"x {op} y" + semi,
                     decl.format("copy") + "cached" + semi]
            if ext == "go":
                # Read the copy to satisfy Go's local-use rule before overwriting cached.
                lines.append("cached = copy")
            lines.append("cached = 2" + semi)
            if coverage == "partial":
                lines.append(branch)
            selected = f"y {op} x"
            lines.append("return " + selected + semi)
            source = head + "\n    " + "\n    ".join(lines) + "\n" + end + "\n"
            yield "Sheet." + ext, source, selected, coverage


class ExpressionReuseLanguages(TestCase):
    def test_availability_across_copies_and_overwrites(self):
        for path, source, selected, coverage in drawings():
            with self.subTest(path=path, expression=selected, coverage=coverage):
                start = source.encode().index(selected.encode())
                req = Request(path, start, start + len(selected), FACT, OPTIONS)
                fact = Inspector({path: source}).decide(req).answer["facts"][FACT]
                self.assertEqual(fact["comparison"], "present" if coverage == "all" else "absent",
                                 fact.get("reasons"))
                self.assertEqual(fact["coverage"], coverage)
