"""Hand-traced ink bodies. Digits record stamp reachability for zero, then nonzero.

Coat forwards to stamp, relay forwards to coat, and paint adds no stamp.
"""


def cards():
    return {
        "calibration": [
            ("plain-dot", ["stamp"], "11"),
            ("gold-ring", [("v0", ["coat"], [])], "10"),
            ("blue-stripe", [("v1", ["relay"], ["paint"])], "01"),
            ("short-rim", [("v1", ["return"], []), "stamp"], "10"),
            ("double-wash", [("v0", ["stamp"], ["coat"])], "11"),

            ("bare-sheet", ["paint"], "00"),
            ("dry-tip", ["paint", "return"], "00"),
            ("split-paper", [("v0", ["paint"], ["return"])], "00"),
            ("opposite-fold", [("v1", [("v0", ["stamp"], [])], [])], "00"),
            ("quiet-brush", [("v0", ["return"], []), ("v0", ["coat"], ["paint"])], "00"),

            ("mist-patch", ["fog"], "?"),
            ("spiral-band", [("v1", ["cycle"], ["paint"])], "?"),
        ],
        "heldout": [
            # The first arm stamps before returning. The other path stamps later.
            ("paired-stencil", [("v1", ["coat", "return"], ["paint"]), "relay"], "11"),
            ("framed-leaf", [("v0", ["paint", ("v0", ["relay"], ["return"])],
                              ["paint"])], "10"),
            ("hidden-stripe", [("v0", [("v1", ["coat"], ["return"])], ["paint"]),
                               "stamp"], "01"),
            ("split-tint", [("v0", ["coat"], []), ("v1", ["stamp"], ["paint"])], "11"),
            ("looped-edge", ["paint", ("v1", ["paint", "return"], []),
                             ("v0", ["relay"], [])], "10"),

            # Both possible stamp sites contradict the enclosing branch.
            ("crossed-dyes", [("v0", [("v1", ["relay"], ["paint"])],
                              [("v0", ["coat"], ["return"])])], "00"),
            ("guarded-ink", [("v1", ["return"], ["paint"]),
                             ("v1", ["relay"], []), "paint"], "00"),
            ("closed-frame", [("v0", [("v0", ["return"], [])], ["paint"]),
                              ("v0", ["stamp"], ["paint"])], "00"),
            ("silent-layer", ["paint", ("v1", [("v0", ["coat"], ["paint"])],
                              ["paint", "return"])], "00"),
            ("pale-corner", [("v0", ["paint"], [("v1", ["return"], ["relay"])]),
                             ("v1", ["stamp"], [])], "00"),

            ("hazy-dot", [("v0", ["paint", "return"], []), "fog"], "?"),
            ("woven-spiral", [("v1", ["paint"], [("v0", ["cycle"], [])])], "?"),
        ],
    }
