"""Inert drawing lessons with hand-traced object identities at a single marker.

Row 0 sets flag to false, row 1 to true. A row counts only if it reaches
the marker. The references are compared immediately after the declaration.
"""

from textwrap import dedent, indent


def _drawing(family, reached, equal, body, *, methods="", paint="", extra=""):
    statements = indent(dedent(body).strip(), "        ")
    helpers = indent(dedent(methods).strip(), "    ") + "\n" if methods else ""
    source = (
        "class Palette {\n"
        "    static void draw(boolean flag) {\n"
        "        Paint left = new Paint();\n"
        "        Paint right = new Paint();\n"
        f"{statements}\n"
        "    }\n"
        f"{helpers}"
        "}\n"
        f"class Paint {{{paint}}}\n"
    )
    if extra:
        source += extra + "\n"
    return dict(family=family, source=source, reached=reached, equal=equal,
                group="guard" if reached is None else "regular")


def _calibration():
    yield _drawing("borrow-brush", [0, 1], [1], """
        if (flag) { right = left; }
        boolean mark = flag;
    """)
    yield _drawing("skip-wash", [0], [], """
        if (flag) { return; }
        boolean mark = flag;
    """)
    yield _drawing("ink-well", [0, 1], [0], """
        left.link = left;
        if (flag) { left.link = right; }
        right = left.link;
        boolean mark = flag;
    """, paint=" Paint link; ")
    yield _drawing("mix-colors", [0, 1], [0, 1], """
        left = mix(right);
        boolean mark = flag;
    """, methods="""
        static Paint mix(Paint tint) { return tint; }
    """)
    yield _drawing("catch-drop", [1], [1], """
        try {
            if (flag) { throw null; }
        } catch (NullPointerException drop) {
            right = left;
            boolean mark = flag;
        }
    """)
    yield _drawing("rinse-tip", [0, 1], [0], """
        try {
            if (flag) { throw new IllegalArgumentException(); }
            left = right;
        } catch (IllegalArgumentException spill) {
            right = new Paint();
        }
        boolean mark = flag;
    """)
    yield _drawing("close-tray", [0], [0], """
        try {
            if (flag) { return; }
        } finally {
            left = right;
        }
        boolean mark = flag;
    """)
    yield _drawing("dot-row", [0, 1], [1], """
        int dot = 0;
        while (dot < 3) {
            dot++;
            if (flag) { right = left; break; }
        }
        boolean mark = flag;
    """)
    yield _drawing("stripe-row", [0, 1], [0], """
        for (int stripe = 0; stripe < 2; stripe++) {
            if (flag) { continue; }
            left = right;
        }
        boolean mark = flag;
    """)
    yield _drawing("stamp-pair", [0, 1], [], """
        int stamp = 0;
        do {
            right = left;
            left = new Paint();
            stamp++;
        } while (stamp < 2);
        boolean mark = flag;
    """)
    yield _drawing("custom-spill", None, None, """
        try {
            throw new Spill();
        } catch (Spill spill) {
            left = right;
        }
        boolean mark = flag;
    """, extra="class Spill extends RuntimeException {}")
    yield _drawing("guest-brush", None, None, """
        right = guest.pick(left);
        boolean mark = flag;
    """, methods="static Artist guest;", extra="interface Artist { Paint pick(Paint tint); }")
    yield _drawing("long-border", None, None, """
        int step = 0;
        while (step < 40) {
            step++;
            right = left;
        }
        boolean mark = flag;
    """)
    yield _drawing("endless-spiral", None, None, """
        left = spiral(right);
        boolean mark = flag;
    """, methods="""
        static Paint spiral(Paint tint) { return spiral(tint); }
    """)


def _heldout():
    yield _drawing("nested-well", [0, 1], [1], """
        right.link = right;
        fill(right, left, flag);
        right = right.link;
        boolean mark = flag;
    """, paint=" Paint link; ", methods="""
        static void fill(Paint well, Paint shade, boolean dark) {
            if (dark) { pour(well, shade); }
        }
        static void pour(Paint pot, Paint shade) { pot.link = shade; }
    """)
    yield _drawing("lift-layer", [0, 1], [0], """
        left = layer(left, right, flag, 0);
        boolean mark = flag;
    """, methods="""
        static Paint layer(Paint base, Paint top, boolean dark, int depth) {
            if (depth < 3) { return layer(base, top, dark, depth + 1); }
            if (dark) { return base; }
            return top;
        }
    """)
    yield _drawing("carry-spill", [1], [], """
        try {
            try {
                if (flag) { throw new IllegalArgumentException(); }
            } catch (IllegalArgumentException splash) {
                right = left;
                throw splash;
            } finally {
                left = new Paint();
            }
        } catch (IllegalArgumentException stain) {
            boolean mark = flag;
        }
    """)
    yield _drawing("save-sketch", [0], [0], """
        try {
            right = left;
        } finally {
            if (flag) { return; }
        }
        boolean mark = flag;
    """)
    yield _drawing("split-wash", [0, 1], [0], """
        try {
            right = wash(left, flag);
        } catch (NullPointerException splash) {
            left = new Paint();
        }
        boolean mark = flag;
    """, methods="""
        static Paint wash(Paint dye, boolean dry) {
            if (dry) { throw null; }
            return dye;
        }
    """)
    yield _drawing("framed-dots", [0, 1], [1], """
        int dot = 0;
        while (dot < 2) {
            dot++;
            try {
                if (flag) { break; }
            } finally {
                right = left;
            }
            right = new Paint();
        }
        boolean mark = flag;
    """)
    yield _drawing("striped-banner", [0, 1], [0, 1], """
        for (int band = 0; band < 3; band++) {
            try {
                if (flag) { continue; }
                right = new Paint();
            } finally {
                left = right;
            }
        }
        boolean mark = flag;
    """)
    yield _drawing("broken-stencil", [0], [], """
        int ring = 0;
        do {
            ring++;
            if (flag) { throw new IllegalArgumentException(); }
            left = new Paint();
        } while (ring < 3);
        boolean mark = flag;
    """)
    yield _drawing("brush-rack", [0, 1], [], """
        Paint rack = left;
        rack.link = right;
        if (flag) { right = new Paint(); }
        left = rack.link;
        if (flag) { left = new Paint(); } else { right = new Paint(); }
        boolean mark = flag;
    """, paint=" Paint link; ")
    yield _drawing("blend-spots", [0, 1], [1], """
        try {
            paint(left, right, flag);
        } catch (IllegalArgumentException fleck) {
            left = left.link;
        }
        boolean mark = flag;
    """, paint=" Paint link; ", methods="""
        static void paint(Paint pot, Paint ink, boolean dotted) {
            pot.link = ink;
            if (dotted) { throw new IllegalArgumentException(); }
        }
    """)
    yield _drawing("custom-smudge", None, None, """
        try {
            if (flag) { throw new Smudge(); }
        } catch (Smudge stain) {
            right = left;
        }
        boolean mark = flag;
    """, extra="class Smudge extends RuntimeException {}")
    yield _drawing("guest-palette", None, None, """
        left = visitor.shade(right, flag);
        boolean mark = flag;
    """, methods="static Painter visitor;",
        extra="abstract class Painter { abstract Paint shade(Paint ink, boolean dark); }")
    yield _drawing("long-fringe", None, None, """
        for (int stitch = 0; stitch < 64; stitch++) {
            left = right;
        }
        boolean mark = flag;
    """)
    yield _drawing("endless-swirl", None, None, """
        right = curl(left);
        boolean mark = flag;
    """, methods="""
        static Paint curl(Paint dye) { return twist(dye); }
        static Paint twist(Paint dye) { return curl(dye); }
    """)


def cases() -> list[dict]:
    return [
        dict(id=f"{split}-{row['family']}", split=split, **row)
        for split, designs in (("calibration", _calibration), ("heldout", _heldout))
        for row in designs()
    ]
