"""Hand traces for board keys, in xy order 00, 01, 10, 11.

One denotes some arrival without a current check. A skipped mark contributes
zero. Nonzero inputs can match a constant, coincide, or be different.
"""


def cards():
    return {
        "calibration": [
            # Only 00 forces the two input keys to coincide.
            ("neighboring-tabs", ["verify x"], "y", "0111"),
            ("shared-notch", ["verify x", "revoke y"], "x", "1001"),
            ("origin-pin", ["certify 0"], "y", "0101"),
            ("second-slot", ["verify 2", "cancel x"], "2", "0011"),

            ("same-tab", ["verify x"], "x", "0000"),
            ("renewed-pin", ["verify y", "cancel x", "certify y"], "y", "0000"),
            ("fixed-pair", ["certify 1", "verify 4", "revoke 1"], "4", "0000"),
            ("origin-only", [
                ("x1", ["return"], []), "verify 0",
            ], "x", "0000"),

            ("misty-tab", ["verify x", "fog x"], "x", "?"),
            ("misty-notch", [("y0", ["fog x"], ["certify y"])], "y", "?"),
        ],
        "heldout": [
            # Certifying zero repairs a collision at 00, but not at x = y = 1.
            ("overlapping-tabs", [
                "certify x", "cancel y", "verify 0",
            ], "x", "0001"),
            # With x = 3 the last check on y can miss the third slot.
            ("third-slot", [
                "verify 3", ("y1", ["return"], []), "revoke x", "certify y",
            ], "3", "0010"),
            ("split-corners", [
                "certify 0", ("x0", ["revoke x", "verify y"], ["cancel y", "verify x"]),
            ], "0", "0110"),
            ("double-fold", [
                ("x1", ["return"], []), "verify y", "certify x",
                ("y0", ["cancel 0"], ["revoke y"]),
            ], "x", "1000"),

            # A collision is repaired by the final check on the other name.
            ("linked-clips", [
                "verify x", "cancel y", "verify y", "revoke y", "certify y",
            ], "x", "0000"),
            ("separate-rails", [
                ("x0", ["return"], []), "verify x", "cancel 0",
                ("y1", ["certify y"], ["revoke y"]),
            ], "x", "0000"),
            ("gated-origin", [
                ("x0", [("y1", ["return"], []), "certify y"],
                 ["verify 0", "cancel x"]),
            ], "0", "0000"),
            ("restored-rim", [
                "verify 4", "revoke y", ("y0", ["cancel 2"], ["certify 4"]),
            ], "4", "0000"),

            ("clouded-rail", [
                "certify 2", ("x1", ["fog x"], ["revoke x"]), "verify 1",
            ], "2", "?"),
            ("clouded-clip", [
                ("y0", ["return"], []), "verify y", "cancel x", "fog x",
            ], "y", "?"),
        ],
    }
