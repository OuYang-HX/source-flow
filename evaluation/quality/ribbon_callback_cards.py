"""Hand-traced ribbon callbacks in pq order 00, 01, 10, 11.

Observe registers ink on channel 2. Any other channel for ink on that
same run counts, even before observe or before a later wash registration.
A dash means the selected registration was skipped.
"""


def cards():
    return {
        "calibration": [
            ("first-stripe", ["ink 1", "observe"], "1111"),
            ("after-fold", ["observe", ("p0", ["send 3"], ["wash 3"])], "1100"),
            ("woven-edge", [("q1", ["relay 4"], ["ink 2"]), "observe"], "0101"),
            ("early-trim", [("p1", ["return"], []), "observe",
                            ("q0", ["ink 1"], [])], "10--"),
            ("split-ribbon", [("p1", ["observe"], ["other 2"]),
                              ("q1", ["send 4"], [])], "--01"),

            ("same-spool", ["send 2", "observe", "ink 2"], "0000"),
            ("separate-paints", ["wash 1", "observe", "other 4"], "0000"),
            ("parallel-bands", [("p0", ["observe"], ["ink 3"])], "00--"),
            ("quiet-patch", [("q0", ["return"], ["relay 2"]), "observe"], "-0-0"),
            ("matched-border", [("p1", ["ink 4"], []),
                                ("p0", ["observe"], ["wash 2"])], "00--"),

            ("cloud-strip", ["opaque 1", "observe"], "?"),
            ("spiral-loop", ["observe", ("q1", ["cycle 1"], [])], "?"),
        ],
        "heldout": [
            # Replacing ink with wash does not erase the earlier registration.
            ("repainted-silk", ["relay 3", "other 3",
                                ("p0", ["observe"], ["return"])], "11--"),
            ("woven-corner", [("q0", ["send 1"], ["other 1"]),
                              ("p1", ["relay 4"], ["ink 2"]), "observe"], "1011"),
            ("folded-tip", ["observe", ("p0", [("q1", ["return"], ["other 2"])], ["return"]),
                            "relay 3"], "1000"),
            ("narrow-trim", [("p0", ["wash 3"], ["send 3"]),
                             ("q1", [("p0", ["relay 2"], []), "observe"], ["other 4"])], "-0-1"),
            ("twin-dashes", [("p1", ["other 3"], ["relay 1"]),
                            ("q0", ["observe", "return"], ["ink 4"])], "1-0-"),

            # The two off-channel registrations occur only on skipped runs.
            ("offset-loom", [("q1", ["send 4"], ["other 4"]),
                             ("q0", ["observe"], ["relay 3"])], "0-0-"),
            ("threaded-arch", [("p0", [("q0", ["return"], ["ink 2"])], ["relay 2"]),
                               "observe", ("q1", ["other 1"], ["send 2"])], "-000"),
            ("hidden-knot", [("p1", [("q0", ["observe"], ["ink 1"])], ["send 4"]),
                             "other 3"], "--0-"),
            ("lined-paper", [("q1", ["other 1", "return"], []),
                             ("p0", ["relay 2"], ["wash 4"]), "observe", "send 2"], "0-0-"),
            ("guarded-edge", [("p0", ["observe", "return"], ["other 2"]),
                              ("q0", ["relay 4"], ["ink 3"])], "00--"),

            ("veiled-thread", [("p1", ["send 2"], ["wash 1"]), "observe",
                               ("q0", ["opaque 1"], [])], "?"),
            ("rolled-coil", [("q0", ["observe", ("p0", ["cycle 1"], [])],
                             ["other 2"])], "?"),
        ],
    }
