"""Shallow palette copies have new outer storage and retain selected rows."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_sharing_helpers import ARGS, CALL, FACT


def python_copy(expr, initial="[[1], [2]]", edits=()):
    lines = [f"a = {initial}", "extra = [[3]]", f"b = {expr}", *edits, CALL]
    return "def paint():\n    " + "\n    ".join(lines) + "\n"


class SharingCopy(TestCase):
    def check(self, source, expected, path="Page.py"):
        start = source.encode().index(CALL.encode())
        req = Request(path, start, start + len(CALL), FACT, ARGS)
        fact = Inspector({path: source}).decide(req).answer["facts"][FACT]
        if expected is None:
            self.assertEqual(fact["comparison"], "unknown")
        else:
            self.assertEqual(fact["comparison"], "present" if expected == "nested" else "absent")
            self.assertEqual(fact["relation"], expected)

    def test_python_copy_forms_preserve_rows_but_not_the_outer_list(self):
        for expr in ("a.copy()", "a[:]", "[*a]", "a + extra", "extra + a"):
            with self.subTest(expr=expr):
                self.check(python_copy(expr), "nested")
                self.check(python_copy(expr, initial="[1, 2]"), "separate")

    def test_replacing_one_shared_row_leaves_only_the_other(self):
        self.check(python_copy("a.copy()", edits=["b[0] = [7]"]), "nested")
        self.check(python_copy("a.copy()", edits=["b[0] = [7]", "a[1] = [8]"]), "separate")

    def test_half_open_bounds_select_only_the_middle_row(self):
        for index, relation in ((0, "nested"), (1, "separate"), (2, "nested")):
            with self.subTest(index=index):
                self.check(python_copy("a[1:2]", "[[1], [2], [3]]", [f"a[{index}] = [9]"]), relation)

    def test_copy_returned_by_local_helper(self):
        source = """def border(rows):
    return rows.copy()

def paint():
    a = [[1]]
    b = border(a)
    emit(a,b)
"""
        self.check(source, "nested")
        self.check(source.replace(CALL, "b[0] = [5]\n    " + CALL), "separate")

    def test_ecma_copy_forms(self):
        for ext in ("js", "ts", "tsx", "ets"):
            void = "" if ext == "js" else ": void"
            for expr in ("a.slice()", "[...a]", "a.concat(extra)", "extra.concat(a)"):
                for nested in (True, False):
                    with self.subTest(ext=ext, expr=expr, nested=nested):
                        kind = ": number[][]" if nested else ": number[]"
                        if ext == "js":
                            kind = ""
                        first, other = ("[[1], [2]]", "[[3]]") if nested else ("[1, 2]", "[3]")
                        source = (f"function paint(){void} {{ let a{kind} = {first}; "
                                  f"let extra{kind} = {other}; let b{kind} = {expr}; {CALL}; }}")
                        self.check(source, "nested" if nested else "separate", "Page." + ext)

    def test_java_array_clone(self):
        for kind, values, relation in (("int[]", "{1, 2}", "separate"),
                                       ("int[][]", "{new int[]{1}}", "nested")):
            with self.subTest(kind=kind):
                source = ("class Page { static void paint() { "
                          f"{kind} a = new {kind}{values}; {kind} b = a.clone(); "
                          "emit(a,b); } }")
                self.check(source, relation, "Page.java")
                if relation == "nested":
                    self.check(source.replace(CALL, "a[0] = new int[]{2}; " + CALL),
                               "separate", "Page.java")

    def test_unsupported_slices_and_unknown_method(self):
        for expr in ("a[-1:]", "a[0:-1]", "a[::2]", "a.reframe()"):
            with self.subTest(expr=expr):
                self.check(python_copy(expr), None)
