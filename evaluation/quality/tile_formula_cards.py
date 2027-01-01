"""Drawing scales for x in -12..15. Each ordinary label records
(reached, mismatches against 3*x+2, smallest actual value, largest actual value).
"""


def cards():
    # Calibration uses direct coefficients, grouping and repeated strokes.
    yield "calibration", "bare-width", ("*", 3, "x"), (28, 28, -36, 45)
    yield "calibration", "short-step", ("+", ("*", 2, "x"), 2), (28, 27, -22, 32)
    yield "calibration", "scaled-rim", ("*", 3, ("+", "x", 2)), (28, 28, -30, 51)
    yield "calibration", "reverse-line", ("-", 2, ("*", "x", 3)), (28, 27, -43, 38)

    yield "calibration", "tile-scale", ("+", ("*", 3, "x"), 2), (28, 0, -34, 47)
    yield "calibration", "offset-first", ("+", 2, ("*", "x", 3)), (28, 0, -34, 47)
    yield "calibration", "triple-stroke", (
        "+", ("+", ("+", "x", "x"), "x"), 2
    ), (28, 0, -34, 47)
    yield "calibration", "paired-strokes", (
        "+", ("*", "x", 2), ("+", "x", 2)
    ), (28, 0, -34, 47)

    yield "calibration", "hidden-width", ("width", "x"), None
    yield "calibration", "blurred-edge", ("+", ("shade", "x"), 2), None

    # Heldout uses differences, cancellation and translated coordinates.
    # Four times the input minus one agrees at x=3 only.
    yield "heldout", "extra-stripe", (
        "-", ("*", 2, ("+", "x", "x")), 1
    ), (28, 27, -49, 59)
    yield "heldout", "lost-stroke", (
        "+", ("+", ("*", "x", 2), ("-", "x", "x")), 2
    ), (28, 27, -22, 32)
    yield "heldout", "uneven-frame", (
        "+", ("*", 2, ("+", "x", 1)), ("-", "x", 1)
    ), (28, 28, -35, 46)
    # x+3 would agree at one half, outside the integer domain.
    yield "heldout", "reversed-inset", ("-", 5, ("-", 2, "x")), (28, 28, -9, 18)

    yield "heldout", "balanced-width", (
        "+", ("-", ("*", 5, "x"), ("*", 2, "x")), 2
    ), (28, 0, -34, 47)
    yield "heldout", "translated-tile", (
        "-", ("*", 3, ("+", "x", 1)), 1
    ), (28, 0, -34, 47)
    yield "heldout", "cancelled-trim", (
        "+", ("+", ("*", 3, "x"), 2), ("-", "x", "x")
    ), (28, 0, -34, 47)
    yield "heldout", "nested-frame", (
        "-", 8, ("*", 3, ("-", 2, "x"))
    ), (28, 0, -34, 47)

    yield "heldout", "mist-strip", ("-", ("*", 4, "x"), ("shade", "x")), None
    yield "heldout", "faded-crease", ("+", 5, ("width", ("-", "x", 1))), None
