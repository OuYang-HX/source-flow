"""Active brush intervals. Bits follow the left and right inputs 00, 01, 10, 11.

Only gaps after a left event with channel 9 enabled can admit the right brush.
Read and see open a key, write and dab close it, independently of other keys.
"""


def cards():
    return {
        "calibration": [
            # The gap immediately after read is already exposed.
            ("late-curtain", ["read 2", "pause 9", "write 2", "resume 9"],
             ["see 2", "dab 2"], "1111"),
            ("matching-strokes", ["see v", "write v"],
             ["read v", "dab v"], "1001"),
            ("open-corner", [("v0", ["return"], []), "read 3", "write 3"],
             ["read 3", "write 3"], "0011"),
            ("side-curtain", ["quiet 8", "see 4", "dab 4", "openup 8"],
             ["see v", "write v"], "0101"),

            ("closed-curtain", ["pause 9", "read 5", "write 5", "resume 9"],
             ["read 5", "write 5"], "0000"),
            ("separate-washes", ["read 1", "dab 1"], ["see 2", "write 2"], "0000"),
            ("skipped-origin", [("v0", ["return"], []), "see v", "dab v"],
             ["read 0", "write 0"], "0000"),
            # Only the first key has an open gap.
            ("covered-tip", ["read 6", "write 6", "quiet 9", "see 7", "dab 7", "openup 9"],
             ["see 7", "write 7"], "0000"),

            ("double-outline", ["read 1", "see 1", "write 1"],
             ["read 1", "dab 1"], "?"),
            ("missing-outline", ["read 2", "write 2"], ["dab 2"], "?"),
        ],
        "heldout": [
            # One resume clears both pauses, leaving a gap before the next pause.
            ("narrow-window", ["quiet 9", "pause 9", "read 0", "openup 9",
                               "pause 9", "write 0", "resume 9"],
             ["read v", "write v"], "1010"),
            # Crossing intervals are legal. Only key 8 survives the first release.
            ("interlaced-bands", ["pause 9", "see 3", "read 8", "dab 3", "resume 9", "write 8"],
             [("v0", ["see 3", "dab 3"], ["see 8", "dab 8"])], "0101"),
            ("opposing-tints", [("v0", ["read 2", "write 2"], ["see 5", "dab 5"])],
             [("v1", ["see 2", "write 2"], ["read 5", "dab 5"])], "0110"),
            ("repeated-shade", ["quiet 9", "read v", "write v", "openup 9",
                                ("v0", ["return"], []), "see v", "dab v"],
             [("v0", ["return"], []), "see 1", "dab 1", "read 6", "write 6"], "0001"),

            # Pausing or reopening a different channel cannot expose the stroke.
            ("layered-curtain", ["quiet 9", "pause 3", "see v", "openup 3", "write v", "resume 9"],
             ["resume 9", "read v", "dab v"], "0000"),
            ("quiet-center", ["see 1", "pause 9", "read 4", "write 4", "resume 9", "dab 1"],
             ["read 4", "see 6", "write 4", "dab 6"], "0000"),
            ("divided-rail", [("v1", ["quiet 9"], []), "read v", "write v", "openup 9"],
             [("v0", ["return"], []), "read v", "write v"], "0000"),
            ("trimmed-fringe", ["pause 9", "see 7",
                                ("v0", ["dab 7", "resume 9", "return"], ["write 7"]),
                                "openup 9", "read 0", "write 0"],
             ["read 7", "dab 7", "see 7", "write 7"], "0000"),

            ("unfinished-loop", ["read v", ("v1", ["return"], []), "write v"],
             ["read 0", "dab 0"], "?"),
            # The two openings collide for the concrete nonzero choice v = 4.
            ("overlapping-wash", ["see 4", "dab 4"],
             ["read v", "see 4", "write v", "dab 4"], "?"),
        ],
    }
