"""Hand-labelled four-tile drawings, with x in the inclusive range -12..15.

Each card gives the guard, index and (reached, below, above, minimum,
maximum). Counts refer to inputs, including repeated index values.
"""


def cards():
    yield "calibration", "low-edge", ("<", "x", 4), "x", (16, 12, 0, -12, 3)
    yield "calibration", "high-edge", (">=", "x", 0), "x", (16, 0, 12, 0, 15)
    yield "calibration", "next-chip", (
        "and", (">=", "x", 0), ("<", "x", 4)
    ), ("+", "x", 1), (4, 0, 1, 1, 4)
    yield "calibration", "previous-row", (
        "and", (">", "x", 0), ("<=", "x", 4)
    ), ("-", "x", 2), (4, 1, 0, -1, 2)

    yield "calibration", "whole-strip", (
        "and", ("<=", 0, "x"), ("<=", "x", 3)
    ), "x", (4, 0, 0, 0, 3)
    yield "calibration", "shifted-grid", (
        "and", (">=", "x", 2), ("<", "x", 6)
    ), ("-", "x", 2), (4, 0, 0, 0, 3)
    yield "calibration", "paired-dots", (
        "or", ("==", "x", 0), ("==", "x", 1)
    ), ("*", 2, "x"), (2, 0, 0, 0, 2)
    yield "calibration", "fixed-petal", ("==", "x", 5), ("-", 7, "x"), (1, 0, 0, 2, 2)

    yield "calibration", "mist-tone", ("and", ("<", "x", 4), ("ink",)), "x", None
    yield "calibration", "hidden-chip", ("==", "x", 2), ("shade",), None

    yield "heldout", "alternating-ink", (
        "or", ("==", "x", 0), ("or", ("==", "x", 2), ("==", "x", 4))
    ), ("-", ("*", 2, "x"), 1), (3, 1, 1, -1, 7)
    yield "heldout", "broken-band", (
        "and", ("and", ("<=", 1, "x"), (">=", 5, "x")), ("!=", "x", 3)
    ), ("-", 6, "x"), (4, 0, 2, 1, 5)
    yield "heldout", "reverse-dabs", (
        "and", (">", 3, "x"), ("<=", 0, "x")
    ), ("-", 3, ("*", "x", 2)), (3, 1, 0, -1, 3)
    yield "heldout", "offset-brush", (
        "and", (">=", ("*", 2, "x"), 2), ("<=", ("*", 2, "x"), 10)
    ), ("-", ("+", "x", "x"), 3), (5, 1, 2, -1, 7)

    yield "heldout", "translated-row", (
        "and", (">=", ("+", "x", 2), 0), ("<", ("+", "x", 2), 4)
    ), ("+", 2, "x"), (4, 0, 0, 0, 3)
    yield "heldout", "two-borders", (
        "or", ("==", 4, "x"), ("==", 7, "x")
    ), ("-", 7, "x"), (2, 0, 0, 0, 3)
    yield "heldout", "central-dot", (
        "or", ("<", "x", 1), (">", "x", 3)
    ), ("+", ("-", "x", "x"), 2), (25, 0, 0, 2, 2)
    yield "heldout", "double-notch", (
        "and", ("<", 2, "x"), ("<", "x", 5)
    ), ("+", ("*", ("-", "x", 3), 2), 1), (2, 0, 0, 1, 3)

    yield "heldout", "fogged-border", (
        "or", ("==", "x", 3), ("and", ("ink",), (">", "x", 4))
    ), ("-", "x", 2), None
    yield "heldout", "veiled-strip", (
        "and", ("<", 0, "x"), ("<=", "x", 3)
    ), ("+", ("shade",), 1), None
