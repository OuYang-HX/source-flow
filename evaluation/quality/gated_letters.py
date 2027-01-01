"""Hand-labelled album captions. Compare titles at one fixed y at a time."""


def decks():
    return {
        "calibration": [
            ("fixed-caption", ("x",), ("y",), ("starts", "a"), 1, 2, 1),
            ("one-letter", ("x",), ("x", "b"), ("eq", "a"), 1, 1, 1),
            ("empty-strip", ("a", "x"), ("y", "x"), ("len", 1), 1, 3, 1),
            ("paired-label", ("x", "y"), ("x",), ("eq", "ab"), 1, 1, 3),

            ("open-tail", ("x",), ("a", "x"), ("starts", "b"), 2, 1, 1),
            ("two-inks", ("x",), ("x", "y"), ("len", 1), 2, 3, 1),
            ("open-caption", ("y",), ("x",), ("eq", "ba"), 2, 1, 2),
            ("final-stroke", ("x", "b"), ("x", "x"), ("ends", "b"), 2, 1, 1),

            ("wrong-initial", ("b", "x"), ("y",), ("starts", "a"), 0, 2, 1),
            ("odd-pair", ("x", "x"), ("x", "a"), ("len", 3), 0, 1, 1),
        ],
        "heldout": [
            ("border-only", ("y", "x", "a"), ("b", "y", "b"), ("ends", "ba"), 1, 2, 3),
            ("double-band", ("x", "b", "x"), ("x", "a", "y"), ("eq", "aba"), 1, 3, 1),
            ("blank-pair", ("y", "x"), ("x", "x", "b"), ("len", 0), 1, 1, 3),
            ("shared-prefix", ("y", "a", "x"), ("x", "y", "x"), ("eq", "bab"), 1, 3, 3),

            ("mirror-strip", ("x", "a", "x"), ("b", "x", "b"), ("len", 3), 2, 1, 1),
            ("crossing-edge", ("y", "x", "b"), ("y", "x"), ("starts", "ab"), 2, 3, 3),
            ("twin-tails", ("x", "x"), ("x", "b", "x"), ("ends", "aa"), 2, 1, 1),
            ("open-center", ("a", "y", "b"), ("y", "x", "y"), ("len", 2), 2, 3, 2),

            ("mismatched-halves", ("x", "y", "x", "y"), ("x", "y"), ("eq", "ab"), 0, 3, 3),
            ("wrong-border", ("y", "x", "b", "a"), ("a", "b"), ("ends", "aa"), 0, 0, 3),
        ],
    }
