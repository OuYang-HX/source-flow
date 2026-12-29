"""A Go package key is lexical. Trivia must not create a distinct package."""
from unittest import TestCase

from jstring import Inspector


def select(left, right, facts, peer="panel/Item.go"):
    before, expr, after = left.split("@")
    main = "panel/Page.go"
    view = Inspector({main: before+expr+after, peer: right})
    if view.evaluator.source_error(peer):
        raise AssertionError(view.evaluator.source_error(peer))
    off = len(before.encode())
    return view.at(main, off, off+len(expr.encode()), facts=facts)["facts"]


class GoPackageTests(TestCase):
    def test_comment_and_separators_do_not_hide_a_shadowing_type(self):
        shift = "package widgets\nfunc paint(x uint8) uint16{return @x << 8@}\n"
        extend = "package widgets\nfunc paint(x int8) int16{return @int16(x)@}\n"
        for comment in (" ", "/* dashboard */", "/*"+"word "*5000+"*/", " /*甲*/ /*乙*/ "):
            for peer in ("panel/Item.go", "panel\\Item.go", "panel/../panel/Item.go"):
                prefix = "package"+comment+"widgets\n"
                with self.subTest(size=len(comment), peer=peer):
                    a = select(shift, prefix+"type uint8 = uint16\n", "shifts,shift_operands", peer)
                    b = select(extend, prefix+"type int8 = uint8\n", "conversions,extensions", peer)
                    for fact in (*a.values(), *b.values()):
                        self.assertFalse(fact["complete"])
                        self.assertTrue(fact["reasons"])

    def test_known_alias_and_different_directory(self):
        code = "package a\nfunc label(x Size) Size{return @x << 9@}\n"
        paired = select(code, "package/*size*/a\ntype Size uint8\n", "shift_operands", "panel\\Item.go")
        self.assertEqual(paired["shift_operands"]["operand"]["bits"], 8)
        unrelated = select(code.replace("Size", "uint8"), "package a\ntype uint8 int16\n",
                           "shifts,shift_operands", "other/Item.go")
        for fact in unrelated.values():
            self.assertEqual((fact["operand"]["bits"], fact["atLeastWidth"]), (8, "all"))

    def test_bad_sibling_precludes_strong_answers(self):
        left = "package p\nfunc task(x int8) int16{return int16(@x << 7@)}\n"
        view = Inspector({"p/l.go": left.replace("@",""), "p\\r.go":"package p\ntype Broken = "})
        start = left.index("@")
        facts = view.at("p/l.go", start, start+len("x << 7"), facts="shifts,shift_operands")["facts"]
        self.assertTrue(all(not f["complete"] for f in facts.values()))
