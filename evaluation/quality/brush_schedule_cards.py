"""Hand-traced simultaneous next steps of two independent brush tasks.

Bits are ordered 00, 01, 10, 11. Each nonzero brush input can take any
nonzero value, including the same value as the other brush's input.
"""


def _blocked():
    return {
        "calibration": [
            ("crossed-rings",
             ["take 1", "take 2", "drop 2", "drop 1"],
             ["take 2", "take 1", "drop 1", "drop 2"], "1111"),
            ("folded-corner",
             [("v0", ["return"], []), "hold 3", "take 4", "drop 4", "freepen 3"],
             ["hold 4", "hold 3", "freepen 3", "freepen 4"], "0011"),
            ("short-brush",
             ["take 0", "read 3", "hold 5", "freepen 5", "drop 0"],
             ["take 5", ("v0", ["hold 0", "freepen 0"], []), "drop 5"], "1010"),
            ("offset-fold",
             ["take 6", ("v0", ["take 7", "drop 7"], []), "drop 6"],
             [("v0", ["return"], []), "take 7", "take 6", "drop 7", "drop 6"], "0100"),

            ("parallel-stems",
             ["take 1", "take 2", "drop 1", "drop 2"],
             ["hold 1", "hold 2", "freepen 2", "freepen 1"], "0000"),
            ("loose-rings",
             ["take 3", "drop 3", "take 4", "drop 4"],
             ["take 4", "take 3", "drop 3", "drop 4"], "0000"),
            # The outer band serializes the two opposite orders.
            ("common-band",
             ["take 9", "take 1", "take 2", "drop 2", "drop 1", "drop 9"],
             ["take 9", "take 2", "take 1", "drop 1", "drop 2", "drop 9"], "0000"),
            ("one-sided-wait",
             ["hold 5", "see 2", "freepen 5"],
             ["take 6", "take 5", "drop 5", "drop 6"], "0000"),

            ("doubled-clip",
             ["take 2", "hold 2", "freepen 2", "drop 2"],
             ["take 2", "drop 2"], "?"),
            ("missing-clip",
             ["hold 6", "freepen 6"], ["take 7", "drop 6"], "?"),
        ],
        "heldout": [
            # Releasing the common band early lets each keep its own ring.
            ("open-band",
             ["take 9", "take 1", "drop 9", "take 2", "drop 2", "drop 1"],
             ["take 9", "take 2", "drop 9", "take 1", "drop 1", "drop 2"], "1111"),
            ("alternate-rims",
             [("v0", ["take 1", "take 3", "drop 3", "drop 1"],
               ["take 3", "take 1", "drop 1", "drop 3"])],
             [("v1", ["hold 1", "hold 3", "freepen 3", "freepen 1"],
               ["hold 3", "hold 1", "freepen 1", "freepen 3"])], "1001"),
            ("late-turn",
             ["hold 4", "freepen 4", ("v0", ["return"], []),
              "take 5", "dab 1", "take 4", "drop 4", "drop 5"],
             ["take 4", ("v1", ["hold 5", "freepen 5"], []), "drop 4"], "0001"),
            ("tucked-wing",
             ["take 2", "hold 6", "drop 2", "take 8", "drop 8", "freepen 6"],
             ["hold 8", ("v1", ["freepen 8", "return"], []),
              "see 7", "hold 6", "freepen 6", "freepen 8"], "1010"),

            # Both need ring 7 before acquiring either of the opposing rings.
            ("retained-band",
             ["hold 7", "take 3", "take 5", "freepen 7", "drop 3", "drop 5"],
             ["take 7", "hold 5", "hold 3", "drop 7", "freepen 5", "freepen 3"], "0000"),
            ("split-tips",
             ["take 4", ("v0", ["drop 4", "return"], []), "drop 4", "hold 1", "freepen 1"],
             ["take 1", "read v", "take 4", "drop 4", "drop 1"], "0000"),
            ("separate-hinges",
             ["hold 2", "take 3", "freepen 2", "take 5", "drop 5", "drop 3"],
             ["take 5", "take 2", "drop 2", "drop 5"], "0000"),
            ("joined-handles",
             ["take 8", "take 0", "drop 8", "drop 0", "take 8", "drop 8"],
             [("v0", ["return"], []), "hold 8", "hold 0", "freepen 8", "freepen 0"], "0000"),

            ("veiled-hinge",
             ["take 3", "fog 2", "drop 3"], ["hold 4", "freepen 4"], "?"),
            ("unfinished-turn",
             ["hold 1", ("v1", ["return"], []), "freepen 1"],
             ["take 1", "take 9", "drop 9", "drop 1"], "?"),
        ],
    }


def _access():
    return {
        "calibration": [
            ("shared-dot", ["write 3"], ["see 3"], "1111"),
            ("variable-tip", ["read v"], ["write 5"], "0011"),
            ("origin-wash", ["hold 4", "dab 0", "freepen 4"], ["read v"], "1010"),
            ("aligned-lines",
             ["take 2", "write v", "drop 2"], ["take 3", "write v", "drop 3"], "1001"),

            ("parallel-glance", ["read v", "see 1"], ["see v", "read 0"], "0000"),
            ("split-ink", ["write 0", "read 1"], ["write 2", "read 1"], "0000"),
            ("single-cover",
             ["take 6", "write 2", "drop 6"], ["hold 6", "see 2", "freepen 6"], "0000"),
            ("skipped-mark",
             [("v0", ["return"], []), "write v"], ["dab 0"], "0000"),

            ("missing-cover", ["drop 3", "write 4"], ["read 4"], "?"),
            ("veiled-ink", ["write 7"], ["fog 2", "see 7"], "?"),
        ],
        "heldout": [
            # The second mark is outside the shared cover.
            ("late-highlight",
             ["hold 2", "write 5", "freepen 2", "dab 5"],
             ["take 2", "see 5", "drop 2"], "1111"),
            # The outer lock can be passed on before either stroke.
            ("passing-cover",
             ["take 8", "hold 3", "drop 8", "write v", "freepen 3"],
             ["hold 8", "take 4", "freepen 8", "read v", "drop 4"], "1001"),
            ("opposite-shades",
             [("v0", ["dab 4"], ["see 8"])],
             [("v0", ["write 8"], ["read 4"])], "0110"),
            ("partial-wash",
             ["take 1", ("v1", ["drop 1", "return"], []), "dab 2", "drop 1"],
             ["hold 1", "read 2", "freepen 1", "see v"], "0100"),

            # Disjoint at the dots, but each must pass the other's retained
            # ring first. Neither can be the second brush to reach its dot.
            ("crossed-covers",
             ["take 1", "take 2", "drop 2", "write 6", "drop 1"],
             ["take 2", "take 1", "drop 1", "read 6", "drop 2"], "0000"),
            ("nested-covers",
             ["hold 4", "take 6", "write v", "drop 6", "freepen 4"],
             ["hold 5", "take 4", "dab v", "drop 4", "freepen 5"], "0000"),
            ("two-panels",
             ["take 2", "dab 8", "drop 2", "take 5", "read 3", "drop 5"],
             ["hold 5", "write 3", "freepen 5", "hold 2", "see 8", "freepen 2"], "0000"),
            ("separate-shades",
             ["take 9", ("v1", ["write v"], ["see 0"]), "drop 9"],
             [("v1", ["return"], []), "read v"], "0000"),

            ("moving-cover",
             ["take v", "read 1", "drop 2"], ["hold 2", "dab 1", "freepen 2"], "?"),
            ("unfinished-highlight",
             ["take 5", "read 2", "drop 5"],
             ["hold 5", "write 2", ("v0", ["return"], []), "freepen 5"], "?"),
        ],
    }


def cards(query):
    return {"blocked": _blocked, "access": _access}[query]()
