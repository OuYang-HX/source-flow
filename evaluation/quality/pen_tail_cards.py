"""Hand-labelled pen strokes. The two leading arguments never count as tail slots.

Both coordinates range independently from zero through three. A valid count
needs one finishing slot in addition to two slots per stroke.
"""


def cards():
    return {
        "calibration": [
            ("single-cap", [], "0", 1, "absent"),
            ("four-pairs", [], "4", 9, "absent"),
            ("sliding-tip", [], "x", 7, "absent"),
            ("reverse-row", [], "3 - y", 8, "absent"),
            ("trimmed-edge", [("edge", "x + 1")], "edge - x", 3, "absent"),
            ("shared-stem", [("stem", "x + y"), ("leaf", "stem + 1")],
             "leaf - y", 9, "absent"),

            # Even a blank stroke requires its finishing slot.
            ("bare-nib", [], "0", 0, "present"),
            ("short-band", [], "3", 6, "present"),
            ("wide-fan", [], "x + y", 9, "present"),
            ("below-rim", [], "y - 1", 9, "present"),
            ("twin-lines", [("lines", "2 * x")], "lines", 7, "present"),
            # At y=3 the four strokes need nine positions, not eight.
            ("clipped-arch", [("arc", "x + y + 1")], "arc - x", 8, "present"),

            ("woven-grid", [], "x * y", 9, "unknown"),
            ("split-ink", [], "x / (y + 1)", 7, "unknown"),
            ("dotted-loop", [("step", "x + 1")], "y % step", 5, "unknown"),
            ("layer-mask", [], "x & y", 4, "unknown"),
        ],
        "heldout": [
            # The two local ribbons cancel to a single stroke.
            ("paired-ribbons", [("rim", "x + 2 * y"), ("band", "y * 2 + x + 1")],
             "band - rim", 3, "absent"),
            ("inverted-pen", [("gap", "3 - x"), ("tip", "gap + y")],
             "tip - y + 1", 9, "absent"),
            ("balanced-petal", [("petal", "x - y")], "x - (petal + y)", 1, "absent"),
            ("roomy-cap", [("span", "2 * (x + y)")], "span - x - (y + y)", 9, "absent"),
            ("doubled-fold", [("fold", "y + 1"), ("crease", "fold + fold")],
             "crease - fold", 9, "absent"),
            ("closed-loop", [("left", "x + 2"), ("right", "4 - x")],
             "left + right - 3", 7, "absent"),

            # Every nonnegative result fits. The corner x=0, y=3 gives -1.
            ("faded-corner", [("ink", "x + 2"), ("wash", "x + y")],
             "ink - wash", 5, "present"),
            ("wide-brush", [("tip", "x + y"), ("heel", "x - y")],
             "tip + heel", 9, "present"),
            ("lost-cap", [("edge", "3 - y")], "edge + y - 1", 4, "present"),
            ("reversed-bristle", [("stem", "x + 1"), ("brush", "stem + 2")],
             "stem - brush", 9, "present"),
            # Two independent coordinates can both contribute at the same corner.
            ("open-crown", [("base", "3 - x")], "base + y", 8, "present"),
            ("tight-frame", [("frame", "2 * (x + 1)"), ("margin", "frame - x")],
             "margin - 1", 8, "present"),

            ("crossed-strokes", [("row", "x + 1"), ("column", "3 - y")],
             "row * column", 8, "unknown"),
            ("divided-rim", [("width", "y + 2"), ("strip", "12 / width")],
             "strip + x", 6, "unknown"),
            ("looped-band", [("ring", "(x + y) % 3")], "ring + 1", 7, "unknown"),
            ("overlaid-dots", [("dots", "x | y")], "dots - x", 5, "unknown"),
        ],
    }
