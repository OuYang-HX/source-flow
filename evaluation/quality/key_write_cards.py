"""Hand-traced drawing slots. Compare rim and edge at the same value of p.

Initially x and y are distinct, z aliases x, k copies a and h copies b.
Only the write history of the final x matters, including overwritten slots.
"""


def cards():
    return {
        "calibration": [
            ("direct-border", ["put x a"], True),
            ("shared-trim", ["send z k", "move z y"], True),
            ("adopted-wash", ["put y k", "move x y"], True),
            ("copied-stripe", ["key h k", "key k b", "send x h"], True),
            ("open-panel", [("p", ["put x rim"], ["send z a"])], True),

            ("separate-frame", ["put y a", "send x b"], False),
            ("fixed-edge", ["put x edge", "put x h"], False),
            ("reset-ink", ["key k h", "send z k"], False),
            ("detached-tip", ["move z y", "put z k", "put x tag"], False),
            # The only branch that records a variable key never displays it.
            ("early-fold", [("p", ["send x a", "return"], ["put x fill"])], False),

            ("hidden-dye", [("p", ["fog x k"], ["put x b"])], None),
            ("looped-rim", [("p", ["send x h"], ["cycle x k"])], None),
        ],
        "heldout": [
            # Both resulting maps have the same slots, but the first key varies.
            ("painted-over", ["send z k", "put x edge", "put z rim"], True),
            ("restored-frame", ["move x y", "send z a", "put x fill", "move x z"], True),
            ("saved-stroke", ["key h a", "key k tag", "move z y", "send z h",
                              ("p", ["move x z"], ["put x k"])], True),
            ("returned-sheet", [("p", ["return"], ["key h k"]), "key k rim", "put x h"], True),
            # The first branch moves the drawing name, the second moves the pen.
            ("crossed-brushes", [("p", ["move x y"], ["move z y"]), "send z b", "put y k"], True),

            ("discarded-layer", ["send x a", "move x y", "put z k", "send x edge"], False),
            # At either fixed p the displayed sheet is the one without the variable write.
            ("opposite-tile", [("p", ["put y k"], ["send z k"]),
                               ("p", ["put x tag"], ["move x y"])], False),
            ("constant-shade", ["key h a", ("p", ["key h edge"], ["key h tag"]),
                                "send z h", "put y a"], False),
            ("hidden-border", ["put x k", ("p", ["return"], ["move x y"]),
                               "send x h"], False),
            ("swapped-papers", ["move x y", "move y z", "key h k", "put y h",
                                "send x b", "put x tag"], False),

            ("clouded-panel", ["move z y", "key h a", ("p", ["fog z h", "move x z"], [])], None),
            ("coiled-band", ["key k b", ("p", ["put z k"], ["cycle z a"]), "send x rim"], None),
        ],
    }
