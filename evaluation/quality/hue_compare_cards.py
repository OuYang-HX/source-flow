"""Hand counts (true rows, disagreements with x < 5) for 28 hue numbers."""


def cards():
    return {
        "calibration": (
            ("include-border", ("<=", 5), (18, 1)),
            ("short-strip", ("<", 3), (15, 2)),
            ("reverse-strip", (">=", 5), (11, 28)),
            ("skip-border", ("!=", 5), (27, 10)),
            ("direct-edge", ("<", 5), (17, 0)),
            ("last-chip", ("<=", 4), (17, 0)),
            ("exclude-upper", ("not", (">=", 5)), (17, 0)),
            ("exclude-tail", ("not", (">", 4)), (17, 0)),
            ("mix-ink", ("ink",), None),
            ("invert-wash", ("not", ("wash",)), None),
        ),
        "heldout": (
            # Swapping chips 1 and 9 preserves the count but changes two rows.
            ("trade-chips", ("or", ("and", ("<", 5), ("!=", 1)), ("==", 9)), (17, 2)),
            ("miss-middle", ("or", ("<=", 2), ("==", 4)), (16, 1)),
            ("extra-tail", ("or", ("<", 5), (">=", 12)), (21, 4)),
            # Missing 3 and 4, plus the six chips from 10 through 15.
            ("outside-frame", ("not", ("and", (">=", 3), ("<=", 9))), (21, 8)),
            ("split-border", ("or", ("<", 4), ("==", 4)), (17, 0)),
            ("cut-end", ("and", ("<=", 5), ("!=", 5)), (17, 0)),
            ("invert-pieces", ("not", ("or", ("==", 5), (">", 5))), (17, 0)),
            ("patch-stripe", ("or", ("<", 1), ("and", (">=", 1), ("<", 5))), (17, 0)),
            ("ink-window", ("and", ("<", 6), ("ink",)), None),
            ("wash-tip", ("or", ("==", 4), ("wash",)), None),
        ),
    }
