"""Hand-labelled brush tasks on channels 7 and 9, ordered 00, 01, 10, 11.

Each nonzero input can independently match any nonzero key. Only locks
held at the two candidate accesses contribute to their intersection.
"""


def cards():
    return {
        "calibration": [
            ("bare-stroke", ["write 2"], ["read 2"], "1111"),
            ("moving-tip", ["dab v"], ["see 0"], "1100"),
            ("different-rings",
             ["take 3", "write 4", "drop 3"],
             ["take 4", "read v", "drop 4"], "0101"),
            # Two independent nonzero choices may coincide.
            ("matching-pins", ["read v"], ["write v"], "1001"),

            ("shared-ring",
             ["take 1", "write 5", "drop 1"],
             ["hold 1", "see 5", "freepen 1"], "0000"),
            ("quiet-tips", ["read v", "see 3"], ["read 0", "see v"], "0000"),
            ("separate-dots", ["write 6", "read 7"], ["dab 8", "read 7"], "0000"),
            ("skipped-zero",
             [("v0", ["return"], []), "write v"],
             ["see 0"], "0000"),

            ("wrong-ring", ["take 2", "write 1", "drop 3"], ["read 1"], "?"),
            ("misty-dot", ["read 2"], ["fog 2", "dab 2"], "?"),
        ],
        "heldout": [
            # The first access is protected. The second has lost the common ring.
            ("second-stroke",
             ["take 1", "hold 2", "write 8", "drop 1", "dab 8", "freepen 2"],
             ["hold 1", "take 3", "see 8", "drop 3", "freepen 1"], "1111"),
            ("offset-corners",
             ["hold 4", ("v0", ["freepen 4", "return"], []), "dab v", "freepen 4"],
             [("v1", ["return"], []), "take 5", "read 6", "drop 5"], "0010"),
            # Both touch key 3. Only the zero/nonzero pair lacks a common lock.
            ("split-ribbons",
             [("v0", ["take 1", "write 3", "drop 1"],
               ["hold 2", "dab 3", "freepen 2"])],
             ["take 2", ("v0", ["hold 1", "see 3", "freepen 1"], ["read 3"]), "drop 2"],
             "0100"),
            ("last-dab",
             ["take 7", "read 0", "drop 7", ("v1", ["write v"], ["see 1"])],
             ["hold 7", "dab 0", "freepen 7", ("v1", ["see v"], [])], "0001"),

            # Different outer sets still intersect at ring 5.
            ("overlapping-rings",
             ["take 2", "hold 5", "dab v", "freepen 5", "drop 2"],
             ["take 3", "take 5", "write v", "drop 5", "drop 3"], "0000"),
            # Each resource has its own matching lock across the two tasks.
            ("paired-stripes",
             ["hold 6", "write 1", "freepen 6", "take 8", "read 2", "drop 8"],
             ["take 8", "dab 2", "drop 8", "hold 6", "see 1", "freepen 6"], "0000"),
            ("opposite-pins",
             [("v1", ["return"], []), "dab v"],
             [("v0", ["return"], []), "write v"], "0000"),
            ("guarded-fold",
             ["take 9", ("v1", ["drop 9", "return"], ["see v"]), "drop 9"],
             ["hold 9", "write 0", "freepen 9", "dab 4"], "0000"),

            ("unfinished-fold",
             ["hold 3", ("v0", ["return"], []), "write 7", "freepen 3"],
             ["take 3", "read 7", "drop 3"], "?"),
            ("moving-ring",
             ["take 4", "see 9", "drop 4"],
             ["take v", "write 9", "drop 4"], "?"),
        ],
    }
