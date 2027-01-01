"""Hand-traced paired brush strokes. The selected brush is on channel 7.

Rows are 00, 01, 10, 11 for the two independent zero/nonzero inputs.
Only a pause of channel 9 at the selected brush's access protects it.
"""


def cards():
    return {
        "calibration": [
            # A later pause cannot protect the first stroke.
            ("early-stroke", ["write 2", "pause 9"], ["read 2"], "1111"),
            ("matching-tips", ["read v"], ["write v"], "1001"),
            ("open-edge", [("v0", ["quiet 9"], []), "dab 3"], ["see 3"], "0011"),
            ("other-channel", ["pause 8", "write 4"], ["pause 7", "read v"], "0101"),

            ("covered-wash", ["pause 9", "write 1", "resume 9"], ["read 1"], "0000"),
            ("two-glances", ["see v"], ["read 5"], "0000"),
            ("separate-tiles", ["write 6", "quiet 9", "dab 4"], ["write 4"], "0000"),
            ("trimmed-leaf", [("v0", ["return"], []), "write v"], ["see 0"], "0000"),

            ("hidden-shade", ["fog 1", "read 3"], ["dab 3"], "?"),
            ("moving-frame", ["pause v", "write 5"], ["see 5"], "?"),
        ],
        "heldout": [
            # One resume removes both registrations of the same pause.
            ("reopened-panel", ["quiet 9", "pause 9", "dab 0", "openup 9", "read v"],
             [("v0", ["return"], ["dab v"])], "0001"),
            ("opposite-hues", [("v0", ["write 6"], ["see 0"])],
             [("v0", ["write v"], ["read v"])], "0110"),
            ("short-ribbon", ["pause 9", ("v1", ["return"], ["resume 9"]), "dab v"],
             [("v1", ["see 0"], ["see 1"])], "0100"),
            # A protected first write and an exposed second read share the same key.
            ("second-coat", ["pause 9", "write 5", "resume 9", "see 5"],
             ["quiet 7", ("v0", ["dab 5"], ["read 5"])], "1010"),

            ("kept-paused", ["quiet 9", "pause 4", "openup 4", "dab v"],
             ["resume 9", "see v"], "0000"),
            ("parallel-inks", [("v0", ["see 0"], ["write v"])],
             [("v1", ["return"], ["read 0"])], "0000"),
            ("covered-pair", [("v1", ["quiet 9"], ["pause 9"]), "read v", "openup 9", "write 8"],
             [("v0", ["write 0"], ["dab 3"])], "0000"),
            ("looped-trim", ["read 2", "pause 9", "write 2", "resume 9", "read 2"],
             ["pause 7", "see 2", "openup 7", "write 3"], "0000"),

            ("clouded-paper", ["quiet 9", "openup 9", "see v"],
             ["fog 1", ("v0", ["write 0"], ["dab 8"])], "?"),
            ("uncertain-band", ["pause 3", "pause v", "openup 3", "dab 6"],
             ["quiet 7", "read 6"], "?"),
        ],
    }
