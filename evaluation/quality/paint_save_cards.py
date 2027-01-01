"""Hand traces in FF, FT, TF, TT order. A dash means store is skipped."""


def cards():
    return {
        "calibration": [
            ("chalk-stick", "", "Object stick = new Chalk();", "stick", "1111"),
            ("split-tray", "", "Object tone = new Ink();",
             "p ? new Chalk() : tone", "0011"),
            ("corner-wash", "",
             "Object wash = null; if (!p && q) { wash = new Chalk(); }",
             "wash", "0100"),
            ("folded-sheet", "",
             "if (p) { return; } Object dye = q ? new Ink() : new Chalk();",
             "dye", "10--"),
            ("brush-pass", "static Object pass(Object tip) { return tip; }",
             "Object brush = q ? new Chalk() : new Ink();", "pass(brush)", "0101"),

            ("ink-pot", "", "Object pot = new Ink();", "pot", "0000"),
            ("bare-paper", "", "", "p ? null : new Ink()", "0000"),
            ("covered-line", "",
             "Object line = new Chalk(); line = new Ink();", "line", "0000"),
            ("closed-box", "",
             "Object box = q ? new Chalk() : new Ink(); if (q) { return; }",
             "box", "0-0-"),
            ("ink-refill", "static Object refill() { return new Ink(); }",
             "if (!p && !q) { return; }", "refill()", "-000"),

            ("unknown-powder", "", "Object powder = new Chalk();",
             "blend(powder)", "?"),
            ("unknown-swatch", "", "Object swatch = Palette.sample;", "swatch", "?"),
        ],
        "heldout": [
            ("reversed-tray",
             "static Object pick(Object first, Object second, boolean on) { "
             "if (on) { return first; } return second; }",
             "Object dark = new Ink(); Object pale = new Chalk();",
             "pick(pale, dark, !p || q)", "1101"),
            # Reassigning base does not change the earlier copy.
            ("saved-stroke", "",
             "Object base = p ? new Chalk() : null; Object copy = base; "
             "base = new Ink(); if (q) { copy = base; }", "copy", "0010"),
            ("diagonal-fold",
             "static Object fold(boolean side, Object edge) { "
             "return side ? edge : new Ink(); }",
             "if (p && q) { return; } Object edge = p ? null : new Chalk();",
             "fold(q, edge)", "010-"),
            ("paired-brushes",
             "static Object brush(boolean on) { return on ? new Ink() : new Chalk(); } "
             "static Object trim(boolean flag) { return brush(!flag); }",
             "if (!q) { return; }", "trim(p)", "-0-1"),
            ("opposite-tips", "",
             "Object tip = null; if (p) { tip = q ? new Ink() : new Chalk(); } "
             "else { tip = q ? new Chalk() : null; }", "tip", "0110"),

            ("washed-edge",
             "static Object clean(Object edge, boolean wash) { "
             "if (wash) { return null; } return edge; }",
             "Object rim = p ? new Chalk() : new Ink();", "clean(rim, p)", "0000"),
            ("reserved-tile", "",
             "boolean blank = !p || q; Object tile = blank ? null : new Chalk(); "
             "if (!blank) { return; }", "tile", "00-0"),
            ("unused-tint",
             "static Object keep(Object tint, Object spare) { return tint; }",
             "Object tint = new Ink(); Object spare = new Chalk(); "
             "if (p && !q) { tint = null; }", "keep(tint, spare)", "0000"),
            # Only TF reaches the last assignment and the call.
            ("single-panel", "",
             "Object panel = new Chalk(); if (!p) { return; } "
             "if (q) { return; } else { panel = new Ink(); }", "panel", "--0-"),
            ("twin-layers",
             "static Object layer(boolean top) { return top ? new Chalk() : new Ink(); } "
             "static Object cover(Object sheet) { return sheet; }",
             "if (p || q) { return; }", "cover(layer(p && q))", "0---"),

            ("recursive-loop",
             "static Object curl(Object stroke) { return curl(stroke); }",
             "Object stroke = new Ink();", "curl(stroke)", "?"),
            ("unknown-coat",
             "static Object coat(Object dye) { return glaze(dye); }",
             "if (p && q) { return; }", "coat(new Ink())", "?"),
        ],
    }
