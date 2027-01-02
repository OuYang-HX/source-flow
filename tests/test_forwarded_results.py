"""Follow a marker result returned by color to its drawing caller."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_result_use_languages import CALL, FACT


OPTIONS = dict(property="unchecked", callers="snapshot")


def drawings():
    # File, forwarding function, caller prefix, checked body, discarded body, closing text.
    yield ("sheet.py", "def color(x):\n    return marker(x)\n",
           "def draw(n):\n    ", "r = color(n)\n    if r < 0:\n        return", "color(n)", "\n")
    yield ("sheet.go", "package sheet\nfunc color(x int) int { return marker(x) }\n",
           "func draw(n int) { ", "r := color(n)\nif r < 0 { return }", "color(n)", " }\n")
    yield ("src/lib.rs", "fn color(x: i32) -> i32 { return marker(x); }\n",
           "fn draw(n: i32) { ", "let r = color(n); if r < 0 { return; }", "color(n);", " }")
    for ext, color, draw, local in (
        ("java", "class Sheet { static int color(int x)", "static void draw(int n)", "int r"),
        ("c", "int color(int x)", "void draw(int n)", "int r"),
        ("cpp", "int color(int x)", "void draw(int n)", "int r"),
        ("js", "function color(x)", "function draw(n)", "let r"),
        *((ext, "function color(x: number): number", "function draw(n: number): void",
           "let r: number") for ext in ("ts", "tsx", "ets")),
    ):
        yield ("Sheet." + ext, color + " { return marker(x); }\n", draw + " { ",
               local + " = color(n); if (r < 0) { return; }", "color(n);",
               " } }" if ext == "java" else " }")


class ForwardedResults(TestCase):
    def check(self, path, source, expected):
        start = source.encode().index(CALL.encode())
        query = Request(path, start, start + len(CALL), FACT, OPTIONS)
        fact = Inspector({path: source}).decide(query).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], expected, fact.get("reasons"))

    def test_caller_checks_or_discards_the_returned_value(self):
        for path, color, draw, checked, discarded, end in drawings():
            for body, expected in ((checked, "absent"), (discarded, "present")):
                with self.subTest(path=path, expected=expected):
                    self.check(path, color + draw + body + end, expected)

    def test_local_copy_before_return(self):
        for path, color, draw, checked, _, end in drawings():
            if path == "sheet.py":
                body = "tone = marker(x)\n    copy = tone\n    return copy"
            elif path == "Sheet.java":
                body = "int tone = marker(x); int copy = tone; return copy"
            else:
                continue
            with self.subTest(path=path):
                forwarded = color.replace("return marker(x)", body)
                self.check(path, forwarded + draw + checked + end, "absent")

    def test_no_visible_caller(self):
        for path, color, *_ in drawings():
            with self.subTest(path=path):
                self.check(path, color + ("}" if path == "Sheet.java" else ""), "unknown")
