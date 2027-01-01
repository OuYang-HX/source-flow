"""Hand-traced brush updates. Rows are 00, 01, 10, 11 for the two inputs.

Only a gap after the last read and before its consuming write can expose
the stroke. A right-hand write must match that particular drawing key.
"""


def cards():
    return {
        "calibration": [
            ("thin-border", ["read 2", "write 2"], ["write 2"], "1111"),
            ("paired-tiles", ["see v", "dab v"], ["write v"], "1001"),
            # Pausing after the read leaves the gap immediately after it open.
            ("late-cover", ["read 4", "pause 9", "write 4"], ["dab v"], "0101"),
            ("raised-edge", [("v0", ["return"], []), "see 3", "write 3"],
             ["read 3", "dab 3"], "0011"),

            ("sealed-rim", ["pause 9", "read 1", "write 1", "resume 9"], ["write 1"], "0000"),
            ("fresh-dots", ["write 5", "dab 5"], ["dab 5"], "0000"),
            ("dry-wash", ["read 6", "write 6"], ["see 6", "write 2"], "0000"),
            # The second read replaces the exposed snapshot under cover.
            ("new-outline", ["read 0", "quiet 9", "see 0", "dab 0"], ["write 0"], "0000"),

            ("mist-strip", ["read 1", "fog 1", "write 1"], ["dab 1"], "?"),
            ("faint-dye", ["see 4", "write 4"], ["fog 4"], "?"),
        ],
        "heldout": [
            # One resume clears both pauses. Reclosing before the write is too late.
            ("lifted-paper", ["pause 9", "quiet 9", "see 0", "openup 9", "pause 9", "dab 0"],
             [("v1", ["return"], ["write v"])], "1010"),
            ("crossed-ribbons", [("v0", ["read 7", "dab 7"], ["see 0", "write 0"])],
             ["quiet 7", "dab v"], "0110"),
            # Another key's read and write leave the first snapshot intact.
            ("inlaid-ribbon", ["quiet 9", "read 3", "read 1", "write 1",
                               ("v1", ["resume 9"], []), "dab 3"],
             [("v0", ["see 3"], ["dab 3"])], "0001"),
            ("second-glaze", ["pause 9", "see v", "write v", "resume 9",
                              ("v0", ["read v"], []), "write v"],
             ["read 0", "write 0"], "1100"),

            # The unmasked second write has no snapshot left to consume.
            ("spent-layer", ["quiet 9", "read v", "dab v", "openup 9", "write v"],
             ["write v", "see 1"], "0000"),
            ("sliding-shield", ["pause 9", "quiet 4", "see 2", "openup 4", "write 2"],
             ["openup 9", "dab 2"], "0000"),
            ("replaced-swatch", ["read 8", "pause 9", ("v0", ["return"], ["read 8"]),
                                 "write 8"], ["write v"], "0000"),
            ("opposite-stamps", [("v0", ["return"], []), "read v", "dab v"],
             [("v1", ["return"], []), "write v"], "0000"),

            ("hazy-screen", ["quiet 9", "read 5", "fog 1", "openup 9", "write 5"],
             ["see 5", "dab 5"], "?"),
            ("hidden-brush", ["read v", "pause 3", "write v"],
             ["quiet 7", "fog 1", "openup 7"], "?"),
        ],
    }
