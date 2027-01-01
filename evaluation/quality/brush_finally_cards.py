"""First brush at exit, in pq order 00, 01, 10, 11.

A dash skips the first brush, zero closes it and one leaves it open after
an explicit throw. A question mark denotes an unresolved brush operation.
"""


def cards():
    return {
        "calibration": [
            ("open-wash", ["first", ("finally", ["throw"], ["use x"])], "1111"),
            ("interrupted-line", ["first",
                ("finally", [("p1", ["throw"], [])], ["use x"]), "close x",
            ], "0011"),
            ("spare-brush", ["first", "second", "alias",
                ("finally", [("q1", ["set z y", "throw"], [])], ["finish z"]),
            ], "0101"),
            ("skipped-stroke", [("p0", ["return"], []), "first", "copy",
                ("finally", ["throw"], [("q1", ["close w"], [])]),
            ], "--10"),
            # The handler returns before the last close, after cleanup runs.
            ("caught-splash", ["first",
                ("finally", [("catch", [("p0", ["throw"], [])], ["return"])], ["use x"]),
                "finish x",
            ], "1100"),

            ("washed-tip", ["first", ("finally", ["throw"], ["close x"])], "0000"),
            ("washed-copy", ["first", "copy",
                ("finally", [("q0", ["throw"], ["return"])], ["finish w"]),
            ], "0000"),
            ("saved-line", ["first", "alias", "second",
                ("finally", ["set x y", "throw"], ["use x", "close z"]),
            ], "0000"),
            ("caught-line", ["first",
                ("catch", [("finally", ["throw"], ["use x"])], ["finish x"]),
            ], "0000"),
            ("short-wash", [("q1", ["return"], []), "first",
                ("finally", [("p1", ["throw"], ["use x"])], ["finish x"]),
            ], "0-0-"),

            ("veiled-tip", ["first", ("finally", ["throw"], ["unknown x"])], "?"),
            ("veiled-copy", ["first", "copy",
                ("finally", [("p1", ["unknown w"], ["throw"])], ["close x"]),
            ], "?"),
        ],
        "heldout": [
            # Returning from cleanup suppresses the throw and bypasses the handler.
            ("covered-splash", ["first", "alias",
                ("catch", [("finally", ["throw"], [("q0", ["return"], [])])],
                 ["close z"]),
            ], "1010"),
            # A throw in cleanup replaces the pending return before the close.
            ("broken-stroke", ["first", "copy",
                ("finally", ["return"], [
                    ("p1", [("q1", ["throw"], [])], []), "finish w",
                ]),
            ], "0001"),
            ("crossed-tips", ["first", "second", "alias", "copy",
                ("finally", [
                    ("finally", ["throw"], [("p0", ["set z y"], ["set w y"])]),
                ], [("q0", ["close z"], ["finish w"])]),
            ], "1001"),
            ("shortened-outline", [("q0", ["return"], []), "first", "second", "alias",
                ("finally", [
                    ("catch", ["throw"], [("p1", ["set z y", "return"], ["use x"])]),
                ], ["close z"]),
            ], "-0-1"),
            # Only the caught path changes which brush the outer cleanup sees.
            ("turned-corner", ["first", "second", "copy",
                ("finally", [
                    ("catch", [("p0", ["throw"], ["return"])],
                     [("q1", ["set w y"], ["use w"])]),
                ], ["finish w"]),
            ], "0100"),

            # The outer cleanup still runs when the inner cleanup returns.
            ("double-rinse", ["first", "alias",
                ("finally", [
                    ("finally", ["throw"], [("p1", ["return"], ["use x"])]),
                ], ["finish z"]),
            ], "0000"),
            ("recovered-brush", ["first", "second", "copy",
                ("catch", [
                    ("finally", ["set x y", "throw"], ["set x w"]),
                ], ["close x"]),
            ], "0000"),
            ("balanced-tips", ["first", "second", "alias",
                ("finally", [
                    ("p0", ["set x y", "throw"], ["set z y", "return"]),
                ], [("p0", ["finish z"], ["close x"])]),
            ], "0000"),
            ("sealed-corner", [("p1", ["return"], []), "first", "copy",
                ("finally", [
                    ("catch", [("q0", ["throw"], ["return"])], ["use w"]),
                ], ["finish x"]),
            ], "00--"),
            ("last-rinse", ["first",
                ("finally", [
                    ("finally", ["use x"], [("q1", ["throw"], ["return"])]),
                ], [("p0", ["close x"], ["finish x"])]),
            ], "0000"),

            ("misty-corner", ["first", "alias",
                ("catch", [("finally", ["throw"], ["use z"])],
                 [("p1", ["unknown z"], ["close x"])]),
            ], "?"),
            ("misty-layer", ["first", "copy",
                ("finally", [
                    ("finally", [("q1", ["throw"], ["return"])], ["use w"]),
                ], ["unknown w"]),
            ], "?"),
        ],
    }
