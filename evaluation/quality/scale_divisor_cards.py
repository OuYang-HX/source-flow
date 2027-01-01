"""Hand-labelled drawing ratios: guard, denominator, (reached, zero, min, max).

The input x runs from -12 through 15. No quotient needs to be evaluated.
"""


def cards():
    yield "calibration", "upper-line", ("<=", "x", 3), "x", (16, 1, -12, 3)
    yield "calibration", "central-fold", (
        "and", (">", "x", 0), ("<=", "x", 6)
    ), ("-", "x", 4), (6, 1, -3, 2)
    yield "calibration", "mirror-arc", (">=", "x", 2), ("-", 2, "x"), (14, 1, -13, 0)
    yield "calibration", "doubled-tile", (
        "and", ("<=", 0, "x"), ("<", "x", 5)
    ), ("-", ("*", 2, "x"), 4), (5, 1, -4, 4)

    yield "calibration", "open-notch", ("!=", "x", 0), "x", (27, 0, -12, 15)
    yield "calibration", "raised-edge", ("<=", 1, "x"), ("+", "x", 2), (15, 0, 3, 17)
    yield "calibration", "left-trim", ("<", "x", 4), ("-", "x", 4), (16, 0, -16, -1)
    yield "calibration", "single-dot", ("==", "x", 3), ("*", "x", 3), (1, 0, 9, 9)

    yield "calibration", "soft-pencil", ("and", ("<", "x", 6), ("ink",)), "x", None
    yield "calibration", "mist-frame", (">", "x", 0), ("shade",), None

    # The denominator vanishes at a single isolated point outside the main band.
    yield "heldout", "detached-panel", (
        "or", ("<", "x", 1), ("==", "x", 7)
    ), ("-", ("*", 2, "x"), 14), (14, 1, -38, 0)
    yield "heldout", "shifted-grid", (
        "and", ("<=", 0, ("+", "x", 3)), ("<", ("+", "x", 3), 6)
    ), ("+", "x", 2), (6, 1, -1, 4)
    # All three admitted inputs produce zero, not just one distinct value.
    yield "heldout", "matching-pins", (
        "or", ("==", "x", 1), ("or", ("==", "x", 3), ("==", "x", 5))
    ), ("-", ("+", "x", "x"), ("*", "x", 2)), (3, 3, 0, 0)
    yield "heldout", "reversed-bars", (
        "and", ("and", ("<=", 1, "x"), (">=", 7, "x")), ("!=", 4, "x")
    ), ("-", 6, ("*", 2, "x")), (6, 1, -8, 4)

    # The range straddles zero but its members are all odd.
    yield "heldout", "odd-stripes", (
        "and", ("<", 0, "x"), (">", 6, "x")
    ), ("-", ("*", "x", 2), 5), (5, 0, -3, 5)
    yield "heldout", "missing-middle", (
        "or", (">", 2, "x"), ("<", 2, "x")
    ), ("*", ("-", "x", 2), 3), (27, 0, -42, 39)
    yield "heldout", "steady-rim", (
        "and", ("!=", "x", 1), ("!=", "x", 2)
    ), ("-", ("+", "x", 3), "x"), (26, 0, 3, 3)
    yield "heldout", "outer-corners", (
        "or", ("<=", ("*", "x", 2), 0), (">=", "x", 8)
    ), ("-", 5, "x"), (21, 0, -10, 17)

    yield "heldout", "hazy-wash", (
        "or", ("==", "x", 4), ("and", ("ink",), (">", "x", 5))
    ), ("-", "x", 6), None
    yield "heldout", "faint-arch", (
        "and", (">=", "x", 1), ("<", "x", 7)
    ), ("-", ("shade",), "x"), None
