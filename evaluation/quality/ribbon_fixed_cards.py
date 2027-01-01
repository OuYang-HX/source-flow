"""Parity of the final run of ~ when only x may change and y stays fixed."""


def cards():
    return {
        "calibration": (
            # In each of these three, set y empty. Changing x from empty to
            # "~" adds exactly one stitch to the final run.
            ("loose-tail", "vary", ("y", "x")),
            ("open-fold", "vary", ("x", "y", "~")),
            ("knotted-tip", "vary", ("y", "a~", "x", "~~")),
            # The fixed a cuts off x. With x empty, changing y from empty
            # to "~" flips parity in each of these three.
            ("plain-stop", "stable", ("x", "a", "y")),
            ("lined-stop", "stable", ("x", "~a~", "y")),
            ("trimmed-stop", "stable", ("x", "aa", "y", "~")),
            # Each unfinished band has one unmodelled piece.
            ("misty-tail", "unknown", ("x", "y", "?")),
            ("misty-fold", "unknown", ("y", "!", "x")),
        ),
        "heldout": (
            # With y empty, x empty gives an even run. Taking x = "a~"
            # leaves only the last stitch despite the two copies of x.
            ("double-loop", "vary", ("y", "x", "x", "y")),
            # With y = "~", x empty leaves three stitches, x = "a"
            # leaves just the final pair.
            ("split-loop", "vary", ("x", "y", "x", "y", "~")),
            # With y empty the three copies of x contribute zero or three
            # stitches for x empty or "~" respectively.
            ("triple-loop", "vary", ("x", "x", "y", "x", "~")),
            # After the last fixed a only y and fixed stitches remain.
            # With x empty, y empty versus "a~" gives run lengths 0/1,
            # 2/1 and 1/2 respectively.
            ("paired-fringe", "stable", ("x", "x", "a", "y", "y")),
            ("spaced-fringe", "stable", ("y", "x", "a~", "y", "~", "y")),
            ("tipped-fringe", "stable", ("x", "y", "x", "~a", "y", "~")),
            # Unknown pieces intervene between repeated threads.
            ("faded-loop", "unknown", ("y", "x", "?", "x", "y")),
            ("faded-fringe", "unknown", ("x", "y", "~", "!", "y", "~")),
        ),
    }
