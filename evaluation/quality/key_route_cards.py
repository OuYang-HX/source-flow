"""Hand traces for paint(x,y) -> layer(a,b) -> show(k), ordered 00,01,10,11.

A row is positive if any visit can see an unchecked key. Each return ends
only its own call, and checks or revocations persist across calls.
"""


def cards():
    return {
        "calibration": [
            ("neighboring-clips",
             ["verify x", "layer x y"],
             ["show b"], ["mark k"], "0111"),
            # The swapped first argument can revoke the second exactly on 00 or 11.
            ("turned-clips",
             ["layer y x"],
             ["verify b", "revoke a", "show b"], ["mark k"], "1001"),
            ("outer-tabs",
             ["verify 0", "layer x 0"],
             ["show a"], [("k1", ["mark k"], [])], "0011"),
            ("second-pass",
             ["verify y", "layer y x"],
             ["show a", "show a"], ["mark k", "revoke k"], "1111"),

            ("straight-pin",
             ["verify y", "layer x y"],
             ["show b"], ["mark k"], "0000"),
            ("double-label",
             ["layer x x"],
             ["verify b", "show a"], ["mark k"], "0000"),
            ("restored-pin",
             ["verify x", "layer x y"],
             ["revoke b", "show a"], ["verify k", "mark k"], "0000"),
            ("origin-tab",
             [("y1", ["return"], []), "verify 0", "layer y x"],
             ["show a"], ["mark k"], "0000"),

            ("faint-layer",
             ["verify x", "layer x y"],
             ["fog a", "show a"], ["mark k"], "?"),
            ("faint-label",
             ["layer y x"],
             ["verify a", "show a"], ["fog k", "mark k"], "?"),
        ],
        "heldout": [
            # The first leaf clears x. Only a collision can affect the second leaf.
            ("crossed-passes",
             ["verify x", "verify y", "layer x y", "layer y x"],
             ["show a"], ["mark k", "revoke k"], "1001"),
            # Returning from the first layer leaves the second layer reachable.
            ("reopened-layer",
             ["verify x", "layer y x", "layer 1 x"],
             [("a0", ["revoke b", "return"], []), "show b"],
             ["mark k"], "1010"),
            ("open-fold",
             ["layer y x"],
             ["verify a", "show a", "show a"],
             [("k0", ["return"], []), "mark k", "revoke k"], "0101"),
            # At x = 4 the check on slot four can be lost before the second visit.
            ("fourth-slot",
             [("y1", ["return"], []), "verify 4", "layer 4 x"],
             ["show a", "revoke b", "show a"],
             [("k1", ["mark k"], ["return"])], "0010"),

            ("restored-passes",
             ["verify x", "layer x y", "verify y", "layer y x"],
             ["show a"], ["mark k", "revoke k"], "0000"),
            # The first visit skips its mark but establishes the next check.
            ("returned-check",
             ["layer 0 x", "layer 1 x"],
             [("a0", ["verify b", "return"], []), "show b"],
             ["mark k"], "0000"),
            ("separate-slots",
             [("x0", ["return"], []), "verify 0", "verify x", "layer x 0"],
             ["show b", "show a"],
             ["mark k", ("k0", ["revoke k", "return"], [])], "0000"),
            ("repaired-corner",
             ["verify y", "layer x y"],
             ["revoke a", "verify a", "show b", "show a"],
             [("k0", ["return"], []), "mark k"], "0000"),

            ("clouded-pass",
             ["verify y", "layer x y", "layer y x"],
             [("a0", ["fog b"], ["verify b"]), "show b"],
             ["mark k"], "?"),
            ("clouded-fold",
             ["verify x", "layer x y"],
             ["show a", "show a"],
             ["mark k", ("k1", ["fog k"], ["verify k"])], "?"),
        ],
    }
