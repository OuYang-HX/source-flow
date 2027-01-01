"""Hand-labelled reference pairs at each individual visit to show(a,b)."""


def _sketch(body, helpers="", *, flag=False):
    params = "boolean flag" if flag else ""
    return ("class Sketch {\n" + helpers +
            f"    static void paint({params}) {{\n        " + body + "\n    }\n}\n")


_VIEW = "    static void panel(Object a, Object b) { show(a,b); }\n"
_PASS = "    static Object trace(Object ink) { return ink; }\n"
_FRESH = "    static Object swatch() { return new Object(); }\n"
_PALETTE = "    static class Palette { Object tone; }\n"


def cards():
    return {
        "calibration": [
            ("copied-line", "must", _sketch(
                "Object a = new Object(); Object b = a; show(a,b);")),
            ("traced-ink", "must", _sketch(
                "Object a = new Object(); Object b = trace(a); show(a,b);", _PASS)),
            # Each visit has a different object, always paired with itself.
            ("matching-panels", "must", _sketch(
                "Object red = new Object(); Object blue = new Object(); "
                "panel(red, red); panel(blue, blue);", _VIEW)),

            ("two-pens", "distinct", _sketch(
                "Object a = new Object(); Object b = new Object(); show(a,b);")),
            ("changed-brush", "distinct", _sketch(
                "Object a = new Object(); Object b = a; a = new Object(); show(a,b);")),
            # Both parameters see both objects, never together as an equal pair.
            ("opposite-panels", "distinct", _sketch(
                "Object red = new Object(); Object blue = new Object(); "
                "panel(red, blue); panel(blue, red);", _VIEW)),

            ("optional-stroke", "may", _sketch(
                "Object a = new Object(); Object b = a; "
                "if (flag) { b = new Object(); } show(a,b);", flag=True)),
            ("mixed-panels", "may", _sketch(
                "Object ink = new Object(); Object chalk = new Object(); "
                "panel(ink, chalk); panel(ink, ink);", _VIEW)),

            ("missing-pen", "unknown", _sketch(
                "Object a = new Object(); Object b = null; show(a,b);")),
            ("unseen-ink", "unknown", _sketch(
                "Object a = new Object(); Object b = blend(a); show(a,b);")),
        ],
        "heldout": [
            ("stored-tint", "must", _sketch(
                "Palette tray = new Palette(); Object a = new Object(); "
                "tray.tone = trace(a); Object b = tray.tone; show(a,b);", _PALETTE + _PASS)),
            ("folded-corners", "must", _sketch(
                "Object a = new Object(); Object b = new Object(); "
                "if (flag) { a = b; } else { b = a; } show(a,b);", flag=True)),
            ("paired-ribbons", "must", _sketch(
                "Object ink = new Object(); Object chalk = new Object(); "
                "ribbon(ink, chalk); ribbon(chalk, ink);",
                _VIEW + _PASS +
                "    static void ribbon(Object left, Object right) { panel(trace(right), right); }\n")),

            # Two invocations of one allocation site create different objects.
            ("fresh-swatches", "distinct", _sketch(
                "Object a = swatch(); Object b = swatch(); show(a,b);", _FRESH)),
            ("overpainted-tray", "distinct", _sketch(
                "Palette tray = new Palette(); tray.tone = new Object(); "
                "Object a = tray.tone; tray.tone = new Object(); "
                "Object b = tray.tone; show(a,b);", _PALETTE)),
            ("clipped-ribbon", "distinct", _sketch(
                "Object red = new Object(); Object blue = new Object(); "
                "if (flag) { return; } flip(red, blue); flip(blue, red);",
                _VIEW + "    static void flip(Object left, Object right) { panel(right, left); }\n",
                flag=True)),

            ("shared-trays", "may", _sketch(
                "Palette tray = new Palette(); Palette spare = new Palette(); "
                "tray.tone = new Object(); spare.tone = new Object(); "
                "if (flag) { spare = tray; } "
                "Object a = tray.tone; Object b = spare.tone; show(a,b);", _PALETTE, flag=True)),
            ("repeated-swatch", "may", _sketch(
                "Object tint = swatch(); panel(tint, trace(tint)); "
                "panel(swatch(), tint);", _VIEW + _FRESH + _PASS)),

            # Both calls return before the sole observation.
            ("closed-panel", "unknown", _sketch(
                "Object ink = new Object(); frame(ink, ink, true); frame(ink, ink, true);",
                "    static void frame(Object a, Object b, boolean closed) { "
                "if (closed) { return; } show(a,b); }\n")),
            ("blank-swatch", "unknown", _sketch(
                "Object ink = new Object(); panel(ink, ink); panel(ink, null);", _VIEW)),
        ],
    }
