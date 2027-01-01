"""Hand-labelled studio assertions. A true first condition returns early.

The four counts are reached, true, false and unknown for the assertion,
with one vote per integer x from -12 to 15. None reserves an opaque call.
"""


def cards():
    yield "calibration", "nonnegative-tone", None, (">=", "x", 0), (28, 16, 12, 0)
    yield "calibration", "missing-dot", None, ("!=", "x", 5), (28, 27, 1, 0)
    yield "calibration", "double-stripe", ("<", "x", 0), (
        "<", ("*", 2, "x"), 8
    ), (16, 4, 12, 0)
    yield "calibration", "raised-line", (">", "x", 7), (
        ">=", ("+", "x", 1), 0
    ), (20, 9, 11, 0)

    yield "calibration", "full-palette", None, ("<=", "x", 15), (28, 28, 0, 0)
    yield "calibration", "narrow-rim", ("<", "x", 1), (">", "x", 0), (15, 15, 0, 0)
    yield "calibration", "cut-edge", (">=", "x", 4), (
        "<=", ("+", "x", 1), 4
    ), (16, 16, 0, 0)
    yield "calibration", "equal-brushes", None, (
        "==", ("+", "x", "x"), ("*", "x", 2)
    ), (28, 28, 0, 0)

    yield "calibration", "mist-wash", None, ("<", ("shade",), 3), None
    yield "calibration", "veiled-tile", ("==", ("shade",), 0), (">", "x", 1), None

    yield "heldout", "single-gap", ("or", ("<", "x", 0), (">", "x", 5)), (
        "!=", ("*", "x", 2), 6
    ), (6, 5, 1, 0)
    # Of the four tones 2..5 excluded by the assertion, only 5 reaches it.
    yield "heldout", "split-arch", ("and", (">=", "x", 2), ("<=", "x", 4)), (
        "or", ("<", "x", 2), (">=", "x", 6)
    ), (25, 24, 1, 0)
    yield "heldout", "lone-stamp", ("!=", "x", 3), (
        ">", ("-", 3, "x"), 0
    ), (1, 0, 1, 0)
    yield "heldout", "crossing-lines", ("==", "x", 0), (
        ">", ("+", ("*", 2, "x"), 1), ("+", "x", 3)
    ), (27, 13, 14, 0)

    yield "heldout", "fitted-band", ("or", ("<", "x", 2), (">", "x", 7)), (
        "and", (">=", ("-", "x", 2), 0), ("<", ("-", "x", 2), 6)
    ), (6, 6, 0, 0)
    yield "heldout", "two-wings", ("and", (">", "x", 1), ("<", "x", 6)), (
        "or", ("<=", ("*", 2, "x"), 2), (">", "x", 5)
    ), (24, 24, 0, 0)
    yield "heldout", "fixed-center", ("!=", ("+", "x", 2), 1), (
        "==", ("-", 1, "x"), 2
    ), (1, 1, 0, 0)
    yield "heldout", "odd-spacing", None, (
        "!=", ("+", ("*", 2, "x"), 1), 4
    ), (28, 28, 0, 0)

    yield "heldout", "cloud-curve", ("<", "x", 0), (
        "and", ("<=", "x", 8), (">", ("shade",), 1)
    ), None
    yield "heldout", "faint-fold", ("or", ("<", "x", 2), ("!=", ("shade",), 3)), (
        "<", ("*", 2, "x"), 9
    ), None
