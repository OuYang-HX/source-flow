"""Hand-count shades inside and after a drawing switch on inputs 0 through 4."""

from unittest import TestCase

from tests.test_guarded_range import ARG, FACT, ask


DOMAIN = dict(ARG, minParameter=0, maxParameter=4)
HEADS = {
    "java": "class Palette { static void paint(int x) { int tone = x;",
    "c": "void paint(int x) { int tone = x;",
    "cpp": "void paint(int x) { int tone = x;",
    "js": "function paint(x) { let tone = x;",
    **{ext: "function paint(x: number): void { let tone: number = x;"
       for ext in ("ts", "tsx", "ets")},
    "go": "package art\nfunc paint(x int) {\n    tone := x",
}


def drawing(ext, inside=False, transfer=False):
    if ext == "go":
        step = "\n        fallthrough" if transfer else ""
        body = ("switch x {\n    case 0: tone = x - 2" + step
                + "\n    case 2: tone = tone + 5"
                + ("\n        emit(tone)" if inside else "")
                + "\n    default: tone = x + 6\n    }")
        return HEADS[ext] + "\n    " + body + ("" if inside else "\n    emit(tone)") + "\n}\n"
    body = ("switch (x) {\n    case 0: tone = x - 2; break;"
            "\n    case 2: tone = tone + 5; " + ("emit(tone); " if inside else "")
            + "break;\n    default: tone = x + 6;\n    }")
    tail = "} }" if ext == "java" else "}"
    return HEADS[ext] + "\n    " + body + ("" if inside else "\n    emit(tone);") + "\n" + tail


class SwitchRangeLanguages(TestCase):
    def check(self, ext, src, expected):
        for options in (DOMAIN, dict(DOMAIN, arithmetic="finite")):
            with self.subTest(ext=ext, arithmetic=options.get("arithmetic", "affine")):
                f = ask(src, "emit(tone)", options, "Palette." + ext).answer["facts"][FACT]
                self.assertEqual(f["comparison"], "present" if any(expected[1:3]) else "absent")
                keys = ("reached", "below", "above", "minimum", "maximum")
                self.assertEqual(tuple(f[key] for key in keys), expected)

    def test_after_switch(self):
        # The two named cases and the default yield -2, 7, 7, 9, 10 in input order.
        for ext in HEADS:
            self.check(ext, drawing(ext), (5, 1, 2, -2, 10))

    def test_inside_second_case(self):
        for ext in HEADS:
            self.check(ext, drawing(ext, inside=True), (1, 0, 0, 7, 7))

    def test_go_explicit_fallthrough_carries_the_first_assignment(self):
        # Input zero now reaches the second body with tone -2, then emits 3.
        self.check("go", drawing("go", transfer=True), (5, 0, 2, 3, 10))
        self.check("go", drawing("go", inside=True, transfer=True), (2, 0, 0, 3, 7))
