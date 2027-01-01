"""Hand traces for main, bridge and leaf in pq order 00, 01, 10, 11.

Only the exception crossing the focus call is tracked. A dash skips that
call, zero means its exception does not escape main, and one means it does.
"""


def cards():
    return {
        "calibration": [
            ("straight-stroke", ["focus"], ["leaf pq"], ["throw"], "1111"),
            ("split-line", ["focus"], ["leaf pq"],
             [("p1", ["throw"], [])], "0011"),
            ("turned-page", ["focus"], ["leaf qp"],
             [("p0", ["throw"], [])], "1010"),
            ("early-corner", [("p0", ["return"], []), "focus"],
             [("q1", ["throw"], ["leaf pq"])], ["return"], "--01"),
            ("raised-brush", [("catch", ["focus"], ["again"])],
             ["leaf pp"], [("q0", ["throw"], [])], "1100"),

            ("soft-stroke", [("catch", ["focus"], ["return"])],
             ["leaf pq"], ["throw"], "0000"),
            # A fresh exception in main is not the one from the call.
            ("new-pigment", [("catch", ["focus"], ["throw"])],
             ["leaf qp"], ["throw"], "0000"),
            ("closed-folder", ["focus"], [("catch", ["leaf pq"], ["return"])],
             [("q1", ["throw"], [])], "0000"),
            ("level-ruler", ["focus", "throw"], ["leaf p0"],
             ["return"], "0000"),
            ("saved-border", [("q0", ["focus"], ["return"])],
             ["leaf pq"], [("catch", ["throw"], ["return"])], "0-0-"),

            ("blurred-page", ["focus"], ["leaf qp"], ["unknown"], "?"),
            ("blurred-line", [("catch", ["focus"], ["unknown"])],
             ["leaf pq"], [("p1", ["throw"], [])], "?"),
        ],
        "heldout": [
            # Replacement happens inside bridge, before the focus boundary.
            ("fresh-wash", [("catch", ["focus"], ["again"])],
             [("catch", ["leaf q0"], ["throw"])],
             [("p1", ["throw"], [])], "0101"),
            ("crossed-folds", [("catch", ["focus"], [
                ("p0", ["again"], ["throw"]),
             ])], ["leaf qp"], [("p0", ["throw"], [])], "1000"),
            # The first call throws for p != 0. Only p == 0 reaches the second.
            ("two-strokes", ["focus"], ["leaf p0", "leaf q1"],
             [("p1", ["throw"], [])], "0111"),
            ("layered-frame", [
                ("catch", [("catch", ["focus"], ["again"])],
                 [("q1", ["again"], ["return"])]),
             ], [("p0", ["return"], []), "leaf 1p"],
             [("q1", ["throw"], [])], "0001"),
            ("hidden-corner", [
                ("p1", ["return"], []), ("catch", ["throw"], ["focus"]),
             ], [("catch", ["leaf qp"], ["again"])],
             [("p0", ["throw"], [])], "10--"),

            # The outer handler rethrows the replacement, not the focus exception.
            ("repainted-frame", [
                ("catch", [("catch", ["focus"], ["throw"])], ["again"]),
             ], ["leaf pp"], [("q1", ["throw"], [])], "0000"),
            # The original is caught twice and the outer handler returns.
            ("sealed-layer", [
                ("catch", [("catch", ["focus"], ["again"])], ["return"]),
             ], [("catch", ["leaf 1q"], ["again"])],
             [("p1", ["throw"], [])], "0000"),
            ("matching-tips", ["focus"],
             ["leaf qq", ("catch", ["leaf 01"], ["return"])],
             [("p0", [("q1", ["throw"], [])], [])], "0000"),
            # A successful focus returns to an older handler. Its rethrow
            # belongs to the stroke that entered that handler.
            ("earlier-stroke", [
                ("catch", ["throw"], ["focus", "again"]),
             ], [("catch", ["leaf pq"], ["return"])],
             [("p0", ["throw"], [])], "0000"),
            ("clipped-edge", [
                ("q1", ["return"], []),
                ("catch", ["focus"], [("p1", ["throw"], ["return"])]),
             ], ["leaf 0p"], [("p0", ["throw"], [])], "0-0-"),

            ("misty-layer", ["focus"],
             [("catch", ["leaf qp"], ["unknown"])],
             [("q1", ["throw"], [])], "?"),
            ("misty-crease", [("p0", ["focus"], ["return"])],
             ["leaf q1"], [("p1", ["unknown"], ["throw"])], "?"),
        ],
    }
