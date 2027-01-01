"""Hand-labelled palette strips. The count cell is outside the search window."""


def cards(mode):
    if mode == "terminated":
        return {
            "calibration": [
                ("blank-header", (0, 3), True),
                ("short-strip", (1, 7, 8), True),
                ("full-strip", (3, 1, 2, 3), True),
                ("tall-header", (30, 6, 2, 5, 4), True),

                ("empty-row", (0, 0), False),
                ("final-dot", (2, 3, 4, 0), False),
                ("leading-dot", (3, 0, 8, 9), False),
                ("twin-dots", (1, 2, 0, 0, 5), False),

                ("faint-edge", (4, 9, 6, 1, 2, 0), None),
                ("faint-stripe", (2, 9, 3), None),
            ],
            "heldout": [
                ("unbroken-wash", (0, 1, 1, 1, 1, 1), True),
                ("long-band", (7, 4, 6, 8, 10, 12, 14, 16), True),
                ("high-tint", (2, 30, 29, 28, 27, 26, 25), True),
                ("wide-fringe", (1, 3, 5, 7, 9, 11, 13, 15, 17), True),

                ("early-gap", (6, 2, 0, 3, 4, 5, 6, 7), False),
                ("late-gap", (1, 5, 4, 3, 2, 1, 0), False),
                ("dotted-frame", (30, 0, 1, 0, 2, 0, 3, 0, 4), False),
                ("bare-margin", (4, 0, 0, 0, 0, 0), False),

                ("misty-frame", (7, 1, 3, 0, 5, 7, 0, 9), None),
                ("misty-fringe", (0, 12, 11, 10, 9, 8, 7), None),
            ],
        }
    if mode == "counted":
        return {
            "calibration": [
                ("missing-end", (1, 8), True),
                ("short-payload", (2, 4, 0, 1), True),
                ("long-payload", (1, 4, 5, 0), True),
                ("oversized-count", (30, 0, 6), True),

                ("empty-payload", (0, 0, 2), False),
                ("single-stroke", (1, 8, 0), False),
                ("paired-strokes", (2, 8, 9, 0, 4), False),
                ("double-end", (3, 4, 6, 8, 0, 0), False),

                ("faded-count", (1, 0, 2, 3), None),
                ("faded-end", (2, 1, 4, 0), None),
            ],
            "heldout": [
                # A later zero at the declared offset cannot repair an earlier one.
                ("second-border", (4, 3, 0, 2, 1, 0, 6), True),
                ("empty-claim", (0, 7, 6, 0, 0, 0), True),
                ("unmarked-strip", (7, 1, 2, 3, 4, 5, 6, 7), True),
                ("one-past-border", (8, 2, 4, 6, 8, 10, 12, 14, 0), True),

                ("wide-border", (7, 1, 3, 5, 7, 9, 11, 13, 0), False),
                ("scattered-dots", (2, 30, 1, 0, 9, 0, 6, 0), False),
                ("zero-width", (0, 0, 0, 4, 5, 6, 7), False),
                ("four-tints", (4, 6, 6, 6, 6, 0, 5, 4, 3), False),

                ("clouded-count", (6, 1, 3, 5, 7, 9, 0), None),
                ("clouded-border", (5, 30, 2, 3, 2, 30, 0, 0), None),
            ],
        }
    raise ValueError("unknown palette strip mode")
