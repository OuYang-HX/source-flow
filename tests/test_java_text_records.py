"""Drawing palettes held by ordinary local Java objects."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request


HOLDER = 'private static final class Palette { String pigment = "ochre", edge; }'
DRAW = """class Drawing {
    %s
    static String draw(boolean left, boolean dark) {
        Palette first = new Palette();
        var second = new Palette();
        Palette brush = left ? first : second;
        brush.pigment = dark ? "umber" : "ochre";
        String tone = first.pigment;
        return tone;
    }
}""" % HOLDER


def ask(source, selected="tone"):
    data = source.encode()
    start = data.rindex(selected.encode())
    request = Request("Drawing.java", start, start + len(selected.encode()), "argument_sources",
                      {"boundary": "function", "choices": "composed-text"})
    return Inspector({"Drawing.java": data}).decide(request)


class JavaTextRecords(unittest.TestCase):
    def check(self, source, groups, selected="tone"):
        decision = ask(source, selected)
        self.assertEqual(decision.reason, Reason.SOLVED, decision.diagnostics)
        fact = decision.answer["facts"]["argument_sources"]
        self.assertEqual(fact["groups"], groups)
        self.assertTrue(fact["complete"])
        self.assertLessEqual(fact["steps"], 32768)
        for private in ("Palette", "pigment", "ochre", "umber", "brush"):
            self.assertNotIn(private, json.dumps(fact))

    def refused(self, source, reason=Reason.UNSUPPORTED):
        decision = ask(source)
        self.assertEqual(decision.reason, reason, decision.diagnostics)
        fact = decision.answer["facts"]["argument_sources"]
        self.assertFalse(fact["complete"] or fact["groups"] or fact["evidence"])

    def test_conditional_alias_and_rebinding(self):
        self.check(DRAW, [[0, 1, 2], [3]])
        self.check(DRAW.replace("return tone;", "return first.pigment;"),
                   [[0, 1, 2], [3]], "first.pigment")
        self.check(DRAW.replace("Palette brush = left ? first : second;",
                                "Palette brush; if (left) brush = first; else brush = second;"),
                   [[0, 1, 2], [3]])
        src = DRAW.replace("Palette brush = left ? first : second;",
                           "var brush = first; if (left) first = new Palette();")
        self.check(src, [[0, 1, 3], [2]])
        self.check(src.replace("first.pigment", "brush.pigment"), [[0, 1], [2, 3]])

    def test_uninitialized_rows_are_not_text(self):
        src = DRAW.replace(".pigment", ".edge")
        self.refused(src)
        self.check(src.replace("first.edge", "brush.edge"), [[0, 1], [2, 3]])
        self.check(src.replace("first.edge", 'left ? first.edge : "ochre"'), [[0, 1, 2], [3]])
        self.refused(DRAW.replace("first.pigment", "first.edge"))
        self.refused(DRAW.replace("brush.pigment =", "if (left) first.edge =")
                     .replace("first.pigment", "first.edge"))

    def test_two_layouts_and_primitive_helper(self):
        src = DRAW.replace(HOLDER, HOLDER + """
            static class Paper { private String pigment; }
            static String label(String ink) { return ink + " border"; }""")
        src = src.replace("String tone = first.pigment;",
                          "Paper paper = new Paper(); paper.pigment = label(first.pigment);"
                          " first.pigment = \"ochre\"; String tone = paper.pigment;")
        self.check(src, [[0, 1, 2], [3]])

    def test_reject_behavior_and_ambiguous_declarations(self):
        for extra in ("Palette() {}", "void paint() {}", "static {}", "{}", "String edge;",
                      "static String wash;", "final String wash = \"ink\";", "String[] wash;",
                      "String wash = mix();", "int width;"):
            with self.subTest(extra=extra):
                self.refused(DRAW.replace(HOLDER, HOLDER[:-1] + extra + "}"))
        for replacement in (HOLDER.replace("static ", ""), HOLDER.replace("Palette {", "Palette extends Ink {"),
                            HOLDER + HOLDER, HOLDER + "static class String { String edge; }", ""):
            with self.subTest(replacement=replacement):
                self.refused(DRAW.replace(HOLDER, replacement))
        self.refused(DRAW + "class Paper {}")
        self.refused(DRAW.replace("String draw(", "<Palette> String draw("))

    def test_reject_unsafe_references(self):
        for old, new in (("new Palette()", 'new Palette("ink")'),
                         ("new Palette()", "new Palette() {}"),
                         ("new Palette()", "new Paper()"),
                         ("Palette first", "Object first"),
                         ("Palette brush", "String brush"),
                         ("first.pigment", "first.paper"),
                         ("brush.pigment =", "brush.pigment +="),
                         ("brush.pigment =", "paint(brush); brush.pigment ="),
                         ("left ? first", "left ? (Palette) first")):
            with self.subTest(new=new):
                self.refused(DRAW.replace(old, new))
        src = DRAW.replace(HOLDER, HOLDER + "static class Paper { String pigment; }")
        self.refused(src.replace("var second = new Palette()", "var second = new Paper()")
                     .replace("Palette brush = left", "var brush = true"))
        self.refused(src.replace("String tone", "second = new Paper(); String tone"))

    def test_share_work_and_field_evidence_limits(self):
        with patch("jstring.guards._MAX_STEPS", 16):
            self.refused(DRAW, Reason.EXHAUSTED)
        fields = " ".join(f"String wash{i};" for i in range(100))
        self.refused(DRAW.replace(HOLDER, HOLDER[:-1] + fields + "}"), Reason.EXHAUSTED)
