"""Drawing captions constrained by the source language's length unit."""
from unittest import TestCase

from tests.test_argument_language import QUEUE, report, select
from tests.test_word_conditions import result
from tests.test_word_identity import RAW


def ribbon(test):
    return f"def paint(x):\n    if {test}:\n        draw(x)\n"


def panel(test):
    return "class Panel { static void paint(String x) { if (" + test + ") { draw(x); } } }"


class WordLengths(TestCase):
    def check(self, src, count, path="page.py", call="draw(x)", **options):
        contract = {**RAW, "letters": "ab", "conditions": "lengths", **options}
        page = report(src, call, contract, path)
        f = result(page)
        self.assertEqual(f["comparison"], {1: "absent", 2: "present", None: "unknown"}[count], src)
        if count is not None:
            self.assertEqual(f["cardinality"], [count], src)
        self.assertEqual(bool(select(page, QUEUE)[0]), count != 1, src)

    def test_empty_caption_and_alphabet_size(self):
        self.check(ribbon("len(x) == 0"), 1)
        self.check(ribbon("len(x) < 1"), 1)
        self.check(ribbon("len(x) == 1"), 2)
        self.check(ribbon("len(x) != 0"), 2)
        self.check(ribbon("len(x) == 1"), 1, letters="a")

    def test_overlapping_endpoints(self):
        edges = 'x.startswith("ab") and x.endswith("ba")'
        self.check(ribbon(edges + " and len(x) <= 3"), 1)  # aba
        self.check(ribbon(edges + " and len(x) <= 4"), 2)  # also abba

    def test_same_entry_read_twice(self):
        src = ('def paint(x):\n    if len(x) > 0 and len(x) <= 1:\n'
               '        draw(x,x)\n')
        self.check(src, 1, call="draw(x,x)", letters="a")
        self.check(src, 2, call="draw(x,x)")
        self.check(src.replace("<= 1", "< 1"), None, call="draw(x,x)")

    def test_scalar_byte_and_utf16_boundaries(self):
        # A palette is one scalar, two UTF-16 units and four UTF-8 bytes.
        letters = "a🎨"
        self.check(ribbon("len(x) == 1"), 2, letters=letters)
        for size, count in ((2, 1), (4, 2)):
            src = "package studio\nfunc paint(x string) {\n if len(x) == %d { draw(x) }\n}\n" % size
            self.check(src, count, "panel.go", letters=letters)
        for size, count in ((1, 1), (2, 2)):
            self.check(panel(f"x.length() == {size}"), count, "Panel.java", letters=letters)
            for ext, param in (("js", "x"), ("ts", "x: string")):
                src = "function paint(%s) { if (x.length === %d) { draw(x); } }" % (param, size)
                self.check(src, count, "panel." + ext, letters=letters)

    def test_empty_method_and_strict_inequality(self):
        self.check(panel("x.isEmpty()"), 1, "Panel.java")
        self.check(panel("!x.isEmpty() && x.length() >= 1"), 2, "Panel.java")
        src = "function paint(x) { if (x.length !== 1 && x.length <= 1) { draw(x); } }"
        self.check(src, 1, "panel.js")

    def test_limits_and_previous_contract(self):
        self.check(ribbon("len(x) == 16"), 1, letters="a")
        self.check(ribbon("len(x) == 17"), None, letters="a")
        self.check(ribbon("len(x) == 0"), None, conditions="local")

    def test_shadowed_length_remains_selected(self):
        self.check("def len(t):\n    return 0\n" + ribbon("len(x) == 0"), None)
        self.check("def paint(x,len):\n    if len(x) == 0:\n        draw(x)\n", None)
