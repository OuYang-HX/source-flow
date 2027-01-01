"""Sibling drawing units, with no preprocessing or compiler invocation."""
from unittest import TestCase

from jstring import Inspector, Request


PROTO = "int gain(int tone);\n"
GAIN = "int gain(int shade) { return shade * 2; }"
PAINT = "void paint(int x) { emit(gain(x)); }"
OPTIONS = dict(selection="argument", argument=0, minParameter=0, maxParameter=4,
               minAllowed=0, maxAllowed=7, helpers="snapshot")


def ask(ext, source, helper=GAIN, *, more=None, selected="emit(gain(x))",
        fact="guarded_range", policy=OPTIONS):
    file = "art/board." + ext
    files = {file: source, "art/hue." + ext: helper, **(more or {})}
    start = source.encode().index(selected.encode())
    request = Request(file, start, start + len(selected.encode()), fact, policy)
    return Inspector(files).decide(request).answer["facts"][fact]


class IntegerDrawingUnits(TestCase):
    def test_prototype_precedes_call(self):
        for ext in ("c", "cpp"):
            with self.subTest(ext=ext):
                f = ask(ext, PROTO + PAINT)
                self.assertEqual(f["comparison"], "present")
                self.assertEqual((f["minimum"], f["maximum"], f["above"]), (0, 8, 1))
                edge, = f["calls"]
                self.assertEqual((edge["sourceFile"], edge["targetFile"]),
                                 ("art/board." + ext, "art/hue." + ext))

    def test_shared_header_and_condition(self):
        selected = "if (gain(x) < 4) { emit(x); }"
        for ext, header in (("c", "hue.h"), ("cpp", "hue.hpp")):
            with self.subTest(ext=ext):
                include = f'#include "{header}"\n'
                source = include + "void paint(int x) { " + selected + " }"
                f = ask(ext, source, include + GAIN, more={"art/" + header: PROTO},
                        selected=selected, fact="condition_state",
                        policy=dict(property="always-true", helpers="snapshot",
                                    minParameter=0, maxParameter=4))
                self.assertEqual(f["comparison"], "absent")
                self.assertEqual((f["trueCount"], f["falseCount"]), (2, 3))

    def test_static_helper_belongs_to_its_own_unit(self):
        source = "static int tint(int n) { return n + 9; }\n" + PROTO + PAINT
        helper = ("static int tint(int n) { return n + 1; }\n"
                  "int gain(int t) { return tint(t); }")
        f = ask("cpp", source, helper)
        self.assertEqual((f["comparison"], f["minimum"], f["maximum"]), ("absent", 1, 5))
        self.assertCountEqual([(c["sourceFile"], c["targetFile"]) for c in f["calls"]],
                              [("art/board.cpp", "art/hue.cpp"), ("art/hue.cpp", "art/hue.cpp")])

    def test_declaration_visibility_and_signature(self):
        for ext in ("c", "cpp"):
            for source, helper in (
                (PAINT, GAIN), (PAINT + PROTO, GAIN),
                ("static " + PROTO + PAINT, GAIN), (PROTO + PAINT, "static " + GAIN),
                ("int gain(int x, int y);" + PAINT, GAIN),
                ("void gain(int x);" + PAINT, GAIN),
                ("int gain(short x);" + PAINT, GAIN),
                (PROTO + PAINT, GAIN + " int gain(int x, int y) { return x + y; }"),
                (PROTO + PAINT, "#define RATE 2\n" + GAIN),
                ("#if 1\n" + PROTO + "#endif\n" + PAINT, GAIN),
            ):
                with self.subTest(ext=ext, source=source, helper=helper):
                    self.assertEqual(ask(ext, source, helper)["comparison"], "unknown")

    def test_header_must_supply_only_direct_declarations(self):
        source = '#include "hue.h"\n' + PAINT
        for headers in ({}, {"other/hue.h": PROTO}, {"art/hue.h": GAIN},
                        {"art/hue.h": "#define gain tint\n" + PROTO},
                        {"art/hue.h": '#include "ink.h"\n', "art/ink.h": PROTO}):
            with self.subTest(headers=headers):
                self.assertEqual(ask("c", source, more=headers)["comparison"], "unknown")

    def test_duplicate_external_definition_and_missing_body(self):
        for ext in ("c", "cpp"):
            with self.subTest(ext=ext):
                duplicate = {"art/extra." + ext: GAIN}
                self.assertEqual(ask(ext, PROTO + PAINT, more=duplicate)["comparison"], "unknown")
                self.assertEqual(ask(ext, PROTO + PAINT, PROTO)["comparison"], "unknown")
