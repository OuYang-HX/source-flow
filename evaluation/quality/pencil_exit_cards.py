"""Hand-traced studio pencils. Rows are pq = 00, 01, 10, 11.

Only the first pencil matters. A dash skips acquisition, a one leaves it
open, and a zero closes it before the ordinary exit.
"""


def cards():
    return {
        "calibration": [
            ("plain-stroke", ["first", "use x"], "1111"),
            ("short-line", ["first", ("p0", ["return"], []), "close x"], "1100"),
            ("spare-tip", ["first", "second", ("q1", ["close y"], ["close x"])], "0101"),
            ("moved-band", ["first", "second", "alias", ("p1", ["set z y"], []),
                            "finish z"], "0011"),
            ("skipped-page", [("p0", ["return"], []), "first",
                              ("q0", ["close x"], [])], "--01"),

            ("closed-stroke", ["first", "use x", "close x"], "0000"),
            ("paired-edges", ["first", ("q0", ["close x"], []),
                              ("q1", ["finish x"], [])], "0000"),
            ("saved-pencil", ["first", "alias", "second", "set x y", "close z"], "0000"),
            ("early-fold", ["first", "copy", ("p1", ["finish w", "return"], []),
                            "close x"], "0000"),
            ("quiet-sheet", [("q1", ["return"], []), "first", "finish x"], "0-0-"),

            ("hidden-ink", ["first", "unknown x"], "?"),
            ("hazy-rim", ["first", "alias", ("q0", ["unknown z"], ["close x"])], "?"),
        ],
        "heldout": [
            # The alias still follows the original, unless the second branch replaces it.
            ("double-shift", ["first", "copy", "second", ("p0", ["set x y"], []),
                              ("q1", ["set w x"], []), "finish w"], "0100"),
            ("corner-exit", ["first", "alias", ("p1", [("q0", ["return"], ["use z"])], []),
                             "close z"], "0010"),
            ("crossed-lines", ["first", "second", "alias",
                               ("p0", ["set x y"], ["set z y"]),
                               ("q0", ["close x"], ["finish z"])], "1001"),
            ("thin-frame", [("q0", ["return"], []), "first", "second", "copy",
                            ("p1", ["set w y"], []), "close w"], "-0-1"),
            ("wrong-brush", ["first", "second", "set x y", "copy",
                             ("p0", ["finish w", "return"], ["close y"])], "1111"),

            # The second test chooses whichever name still holds the first pencil.
            ("parallel-lines", ["first", "second", "copy",
                                ("q1", ["set x y"], ["set w y"]),
                                ("q0", ["finish x"], ["close w"])], "0000"),
            ("inner-fold", ["first", "alias", ("p0", [
                ("q1", ["close z", "return"], ["use x"]), "finish z", "return"
            ], []), "close x"], "0000"),
            ("restored-band", ["first", "second", "alias", "copy", "set x y",
                               ("p1", ["set x w"], ["set x z"]), "finish x"], "0000"),
            ("split-canvas", [("p1", ["return"], []), "first", "second", "alias",
                              ("q0", ["set x y", "close z", "return"], []), "finish x"], "00--"),
            ("traced-leaf", ["first", "copy", ("q0", ["use w"], ["finish w", "return"]),
                             ("q0", ["close x"], [])], "0000"),

            ("mist-corner", ["first", "copy", ("p1", [("q1", ["unknown w"], [])], []),
                             "use x"], "?"),
            ("missing-stamp", [("q1", ["return"], []), "first", "second", "alias",
                               "set x y", "unknown z"], "?"),
        ],
    }
