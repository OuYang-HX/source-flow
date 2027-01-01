"""Handwritten mural exercises and componentwise minima on the integer grid."""


_LESSONS = {
    ("stamp", "calibration"): (
        ("early-stamp", ("x", "y", "x + 1", "x + y"), (-1, 0, 0)),
        ("late-stamp", ("x + 2", "y", "x", "x + 5"), (2, 0, -1)),
        ("flush-stamp", ("x", "y", "x", "x + y"), (0, 0, 0)),
        ("roomy-stamp", ("y + 1", "x + 1", "y", "x + y + 3"), (1, 1, 1)),
        ("grid-stamp", ("x", "y", "x", "x + x * y"), None),
    ),
    ("stamp", "heldout"): (
        ("shifted-band", ("x + y", "x + 1", "2 * x", "2 * x + y + 1"), (-3, 1, 0)),
        ("short-band", ("2 * y", "x", "y", "2 * y + 3"), (1, 0, -1)),
        ("trimmed-band", ("x + 3", "5 - y", "x + y - 1", "x + 8 - y"), (0, 0, 0)),
        ("wide-band", ("2 * x + y", "y + 1", "x + y", "2 * x + 2 * y + 3"), (1, 1, 2)),
        ("split-band", ("x", "y", "x", "x + x / y"), None),
    ),
    ("fit", "calibration"): (
        ("short-wall", ("x", "y", "x + 3"), (-1,)),
        ("wide-sketch", ("x + 1", "y", "x + y"), (-1,)),
        ("flush-wall", ("x", "y", "x + y"), (0,)),
        ("side-space", ("y", "2", "y + 4"), (2,)),
        ("grid-wall", ("x * y", "x", "12"), None),
    ),
    ("fit", "heldout"): (
        ("double-panel", ("2 * x", "y + 1", "x + y + 3"), (-2,)),
        ("tapered-panel", ("5 - y", "x", "x + y"), (-3,)),
        ("paired-panel", ("x + y", "4 - x", "y + 4"), (0,)),
        ("inset-panel", ("2 * (y + 1)", "x", "3 * y + x + 2"), (1,)),
        ("split-panel", ("x + 1", "x / y", "y + 6"), None),
    ),
    ("mirror", "calibration"): (
        ("short-pair", ("x", "2 * x + 2", "y"), (-2,)),
        ("large-gap", ("y", "2 * y + x", "x + 1"), (-1,)),
        ("flush-pair", ("x", "2 * x + y", "y"), (0,)),
        ("spare-gap", ("y", "3 * y + 2", "2"), (1,)),
        ("grid-pair", ("x", "x * y", "y"), None),
    ),
    ("mirror", "heldout"): (
        ("overlap", ("x + y", "3 * x + y", "1"), (-4,)),
        ("tight-fold", ("5 - x", "8 + y", "x + y"), (-1,)),
        ("even-fold", ("x + 1", "x + 6 + y", "y"), (0,)),
        ("broad-fold", ("2 * y", "4 * y + x + 3", "x"), (3,)),
        ("split-fold", ("x / y", "2 * x + 3", "y"), None),
    ),
    ("quota", "calibration"): (
        ("extra-tile", ("x", "x + 1"), (-1,)),
        ("extra-row", ("x + 1", "5 - y"), (-3,)),
        ("full-row", ("y", "y"), (0,)),
        ("spare-tile", ("x", "5 - x"), (3,)),
        ("grid-tile", ("x * y", "y"), None),
    ),
    ("quota", "heldout"): (
        ("long-strip", ("5 - y", "2 * y + x"), (-2,)),
        ("heavy-strip", ("x", "2 * x + 4 - y"), (-7,)),
        ("balanced-strip", ("y", "8 - 2 * y + x"), (0,)),
        ("light-strip", ("x", "9 - 2 * x"), (3,)),
        ("split-strip", ("y", "x / y"), None),
    ),
}


def cards() -> list[dict]:
    return [
        dict(model=model, family=family, split=split, args=args, margins=margins)
        for (model, split), group in _LESSONS.items()
        for family, args, margins in group
    ]
