"""Inert brush exercises. Trace positions follow pq = 00, 01, 10, 11.

Track the first brush through both caught and escaping throws. A dash skips
acquisition, zero closes that brush, and one leaves it open after a throw.
"""


def cards():
    return {
        "calibration": [
            ("wet-tip", ["first", "use x", "throw"], "1111"),
            ("broken-stroke", ["first", ("p0", ["throw"], []), "close x"], "1100"),
            ("unfinished-rim", ["first", "alias",
                                ("catch", [("q1", ["throw"], []), "finish z"], ["use x"])], "0101"),
            # The handler closes the spare brush instead of the first.
            ("spare-bristle", ["first", "second",
                               ("catch", ["throw"], [("p1", ["close y"], ["close x"])])], "0011"),
            ("short-canvas", [("q0", ["return"], []), "first",
                              ("p1", ["throw"], []), "finish x"], "-0-1"),

            ("dry-stroke", ["first", "close x", "throw"], "0000"),
            ("caught-wash", ["first", ("catch", ["throw"], ["finish x"])], "0000"),
            ("joined-lines", ["first", "copy",
                              ("catch", [("p0", ["throw"], ["use w"])], ["use x"]),
                              "close w"], "0000"),
            ("paired-points", ["first", "alias", ("q1", ["close z", "throw"], []),
                               "finish x"], "0000"),
            ("folded-page", [("p1", ["return"], []), "first",
                             ("catch", [("q0", ["throw"], []), "close x"], ["finish x"])], "00--"),

            ("clouded-brush", ["first", ("catch", ["throw"], ["unknown x"])], "?"),
            ("blurred-mark", ["first", "alias", ("q1", ["unknown z", "throw"], ["close x"])], "?"),
        ],
        "heldout": [
            # The copied name is rebound only on the branch that also throws.
            ("crossed-tips", ["first", "second", "copy",
                              ("catch", [("p1", ["set w y", "throw"], []), "close x"],
                               [("q0", ["finish w"], ["close x"])])], "0010"),
            ("torn-edge", ["first", "alias",
                           ("p0", [("q1", ["throw"], []), "close z", "return"], ["use x"]),
                           "finish z"], "0100"),
            # A return from the handler skips the common closing step.
            ("hasty-wash", ["first", "copy",
                            ("catch", [("q1", ["throw"], ["use w"])],
                             [("p1", ["return"], ["use x"])]), "finish w"], "0001"),
            ("opposite-panels", ["first", "second", "alias",
                                 ("p0", ["set x y"], ["set z y"]),
                                 ("catch", ["throw"], [("q0", ["finish x"], ["close z"])])], "1001"),
            ("partial-sheet", [("p0", ["return"], []), "first", "second", "copy",
                               "set x y", ("catch", [("q0", ["throw"], []), "finish w"],
                                           ["close x", "return"])], "--10"),

            # The inner handler consumes the first throw. Only the other arm
            # can transfer directly to the outer handler.
            ("layered-ink", ["first", "alias",
                             ("catch", [("p1", [("catch", ["throw"], ["close z"])], ["throw"])],
                              ["finish x"])], "0000"),
            ("saved-palette", ["first", "copy", "second", "set x y",
                               ("catch", [("q0", ["throw"], ["use x"])],
                                ["finish w", "return"]), "close w"], "0000"),
            ("clean-border", ["first", "second", "alias",
                              ("q1", ["set z y"], ["set x y"]),
                              ("catch", ["throw"], [("q1", ["close x"], ["close z"])])], "0000"),
            ("quiet-trim", [("q1", ["return"], []), "first", "copy",
                            ("p0", ["finish w", "throw"], ["close x", "return"])], "0-0-"),
            ("sealed-tile", ["first", "alias", "copy",
                             ("catch", [("p1", ["throw"], []), "finish z", "return"],
                              [("q0", ["use w"], ["use z"])]), "close w"], "0000"),

            ("hidden-rinse", ["first", "second", "alias", "set x y",
                              ("catch", [("p0", ["throw"], []), "close z"], ["unknown z"])], "?"),
            ("mist-layer", [("q0", ["return"], []), "first", "copy",
                            ("catch", ["throw"], [("p1", ["unknown w"], ["finish x"])])], "?"),
        ],
    }
