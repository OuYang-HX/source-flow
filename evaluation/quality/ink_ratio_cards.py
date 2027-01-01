"""Hand counts for the divisor on admitted, non-null int4 drawing rows.

Each summary is (reached, zero, minimum, maximum) for x in -12..15.
"""


def cards():
    return {
        "calibration": [
            ("shifted-wash", "/", ("<", 4), ("+", "x", 1), (16, 1, -11, 4)),
            ("first-tile", "%", (">=", 2), ("-", "x", 2), (14, 1, 0, 13)),
            ("single-dot", "/", ("=", 5), ("-", 10, ("*", 2, "x")), (1, 1, 0, 0)),
            ("last-brush", "%", ("<=", 0), ("+", "x", "x"), (13, 1, -24, 0)),

            ("missing-stripe", "/", ("<>", 1), ("-", "x", 1), (27, 0, -13, 14)),
            ("bright-border", "%", (">", 3), ("-", ("*", 2, "x"), 5), (12, 0, 3, 25)),
            ("odd-ticks", "/", ("<=", 7), ("+", ("*", 2, "x"), 1), (20, 0, -23, 15)),
            ("reversed-scale", "%", (">=", 0), ("-", 17, "x"), (16, 0, 2, 17)),

            ("misty-line", "/", (">", 1), ("tint",), None),
            ("misty-edge", "%", ("<", 6), ("+", ("wash",), 2), None),
        ],
        "heldout": [
            ("three-dabs", "%", ("IN", 0, 3, 8), ("-", ("*", 3, "x"), 9), (3, 1, -9, 15)),
            ("level-shades", "/", ("BETWEEN", 2, 9), ("-", "x", "x"), (8, 8, 0, 0)),
            ("inner-frame", "%", ("NOT", ("OR", ("<", 3), (">", 8))),
             ("-", 6, "x"), (6, 1, -2, 3)),
            ("split-ruler", "/", ("OR", ("<", 2), (">=", 13)),
             ("-", ("*", "x", 2), 28), (17, 1, -52, 2)),

            ("short-band", "/", ("AND", (">", 0), ("<=", 6)),
             ("-", ("*", "x", 2), 7), (6, 0, -5, 5)),
            ("cutout-panel", "%", ("NOT", ("BETWEEN", 2, 6)),
             ("-", "x", 4), (23, 0, -16, 11)),
            ("constant-gap", "/", ("IN", 1, 4, 9),
             ("-", ("+", "x", 3), "x"), (3, 0, 3, 3)),
            ("outer-panels", "%", ("OR", ("<", 3), (">", 10)),
             ("-", 8, "x"), (20, 0, -7, 20)),

            ("foggy-panels", "/", ("IN", 1, 6, 8), ("-", 4, ("glaze",)), None),
            ("foggy-ruler", "%", ("BETWEEN", 0, 5), ("*", 2, ("shade",)), None),
        ],
    }
