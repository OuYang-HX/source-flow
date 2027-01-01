"""Hand-labelled shade intervals in the classroom domain from -12 to 15."""


def cards():
    split = "calibration"
    yield split, "blue-wash", ("<=", "x", 7), [(-12, 7)]
    yield split, "short-stroke", (">", 6, "x"), [(-12, 5)]
    yield split, "blank-square", (
        "and", ("<", "x", 8), ("!=", "x", 0)
    ), [(-12, -1), (1, 7)]
    yield split, "gold-dot", (
        "or", ("<=", "x", 2), ("==", 6, "x")
    ), [(-12, 2), (6, 6)]

    yield split, "full-palette", (
        "and", (">=", "x", 0), ("<=", "x", 7)
    ), [(0, 7)]
    yield split, "inner-rim", (
        "and", ("<", 1, "x"), (">", 7, "x")
    ), [(2, 6)]
    yield split, "red-chip", ("==", "x", 4), [(4, 4)]
    yield split, "paired-hues", (
        "or", ("==", 0, "x"), ("==", "x", 7)
    ), [(0, 0), (7, 7)]

    yield split, "cloud-tint", ("and", ("<=", "x", 5), ("other",)), None
    yield split, "hazy-tip", ("or", ("other",), ("==", "x", 3)), None

    split = "heldout"
    yield split, "two-gaps", (
        "and", (">=", 7, "x"), ("and", ("!=", 1, "x"), ("!=", "x", 5))
    ), [(-12, 0), (2, 4), (6, 7)]
    yield split, "split-panel", (
        "or", ("<", "x", 0), ("and", ("<=", 3, "x"), ("<", "x", 7))
    ), [(-12, -1), (3, 6)]
    yield split, "masked-stripe", (
        "and", ("<", "x", 8), ("not", ("and", (">=", "x", 0), ("<=", "x", 4)))
    ), [(-12, -1), (5, 7)]
    yield split, "fine-lines", (
        "and", ("<=", "x", 6), ("or", ("not", ("<=", 2, "x")), ("==", "x", 4))
    ), [(-12, 1), (4, 4)]

    yield split, "framed-dye", (
        "not", ("or", (">", 0, "x"), ("<", 7, "x"))
    ), [(0, 7)]
    yield split, "ivory-band", (
        "and", ("not", ("<", "x", 0)), ("and", ("!=", "x", 3), ("<", "x", 6))
    ), [(0, 2), (4, 5)]
    yield split, "twin-ribbons", (
        "or", ("and", (">", "x", 0), ("<", "x", 3)),
        ("and", ("<=", 5, "x"), (">=", 7, "x"))
    ), [(1, 2), (5, 7)]
    yield split, "last-mark", (
        "and", ("not", ("!=", 7, "x")), (">", "x", 2)
    ), [(7, 7)]

    yield split, "dim-patch", (
        "and", ("<", "x", 8), ("or", (">=", "x", 0), ("other",))
    ), None
    yield split, "mist-border", (
        "not", ("or", ("other",), (">", "x", 6))
    ), None
