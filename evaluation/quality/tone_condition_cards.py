"""Hand counts of true rows for integer tones -12 through 15 inclusive.

Each comparison uses x as its left operand. None reserves an unknown call.
"""


def cards():
    return {
        ("always-false", "calibration"): (
            ("past-rim", (">", 15), 0),
            ("two-dots", ("and", ("==", 2), ("==", 5)), 0),
            ("closed-fold", ("and", ("<", 3), (">=", 3)), 0),
            ("empty-gap", ("and", (">", 6), ("<", 7)), 0),

            ("single-speck", ("==", 0), 1),
            ("warm-half", (">", 0), 15),
            ("short-band", ("and", (">=", 2), ("<=", 6)), 5),
            ("twin-tips", ("or", ("==", 1), ("==", 8)), 2),

            ("mist-edge", ("and", ("<", 4), ("ink",)), None),
            ("hidden-rose", ("and", ("==", 7), ("wash",)), None),
        ),
        ("always-false", "heldout"): (
            ("vanished-spot", ("not", ("or", ("==", 4), ("!=", 4))), 0),
            ("blocked-stripes", ("and", ("or", ("==", 3), ("==", 5)), (">", 6)), 0),
            ("two-gaps", ("or", ("and", (">", 1), ("<", 2)),
                          ("and", (">", 8), ("<", 9))), 0),
            ("inner-hole", ("and", ("and", (">=", 7), ("<", 8)), ("!=", 7)), 0),

            ("notched-rim", ("and", ("and", (">", 0), ("<", 8)), ("!=", 4)), 6),
            ("distant-edges", ("or", ("<", 1), (">", 12)), 16),
            ("outside-band", ("not", ("and", (">=", 2), ("<=", 9))), 20),
            ("spaced-pins", ("and", ("or", ("==", 3), ("==", 10)), ("!=", 6)), 2),

            ("hazy-corner", ("and", ("not", ("wash",)), (">=", 12)), None),
            ("soft-ring", ("and", ("or", ("<", 3), ("==", 6)), ("ink",)), None),
        ),
        ("always-true", "calibration"): (
            ("full-frame", ("<=", 15), 28),
            ("both-sides", ("or", ("<", 5), (">=", 5)), 28),
            ("all-chips", ("or", ("==", 6), ("!=", 6)), 28),
            ("stepped-seam", ("or", ("<=", 2), (">=", 3)), 28),

            ("short-frame", ("<", 15), 27),
            ("sunlit-half", (">=", 0), 16),
            ("missing-ink", ("!=", 2), 27),
            ("blank-band", ("or", ("<", 3), (">", 5)), 25),

            ("blurred-border", ("or", ("<", 8), ("ink",)), None),
            ("veiled-pin", ("or", ("wash",), ("!=", 2)), None),
        ),
        ("always-true", "heldout"): (
            ("unbroken-arc", ("not", ("and", (">=", 8), ("<", 6))), 28),
            ("joined-bands", ("or", ("<", 2), ("or", ("and", (">=", 2), ("<=", 5)),
                             (">", 5))), 28),
            ("restored-dot", ("or", ("and", ("!=", 9), ("<=", 15)), ("==", 9)), 28),
            ("overlaid-strips", ("and", ("or", ("<=", 3), (">", 1)),
                                 ("or", ("<", 12), (">=", 10))), 28),

            # The integer 5 alone falls between these three pieces.
            ("open-seam", ("or", ("<", 2), ("or", ("and", (">=", 2), ("<", 5)),
                           (">", 5))), 27),
            ("masked-pair", ("not", ("or", ("==", 0), ("==", 15))), 26),
            ("cut-strip", ("and", ("or", ("<", 6), (">=", 6)), ("<=", 11)), 24),
            ("pale-corners", ("or", ("not", (">=", 0)), ("and", (">", 10), ("<", 14))), 15),

            ("hidden-petal", ("not", ("and", ("ink",), ("==", 2))), None),
            ("cloud-gap", ("or", ("wash",), ("or", ("<", 4), (">", 4))), None),
        ),
    }
