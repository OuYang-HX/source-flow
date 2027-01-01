"""Paper geometry traces in xy order 00, 01, 10, 11.

Automatic tracks the chosen strip's storage. Element marks exactly the
one-past position. Leaving a strip even temporarily invalidates the trace.
"""


def cards():
    return {
        "calibration": (
            ("folded-ray", "automatic", "0011",
             (("ray", "local", 3), ("line", "static", 4)),
             (), "x ? ray + 1 : line"),
            ("short-arc", "automatic", "1111",
             (("arc", "local", 2),),
             (("tip", "arc + x"),), "step(tip, y)"),
            ("steady-grid", "automatic", "0000",
             (("grid", "static", 5),),
             (("dot", "grid + 2"),), "dot - y"),
            ("fixed-corner", "automatic", "0000",
             (("tile", "static", 2), ("edge", "static", 3)),
             (), "y ? tile + x : edge + 2"),
            ("faded-line", "automatic", "?",
             (("line", "local", 4),), (), "unbound(line)"),
            ("crossed-origin", "automatic", "?",
             (("stem", "static", 3),), (), "(stem - x) + x"),

            # Positions 0, 1, 1, 2 reach the end only on the last row.
            ("two-steps", "element", "0001",
             (("track", "static", 2),), (), "(track + x) + y"),
            ("outer-rim", "element", "1100",
             (("rim", "static", 4),),
             (("tip", "rim + 4"),), "tip - x"),
            ("inner-tick", "element", "0000",
             (("axis", "static", 3),),
             (("tick", "axis + x"),), "step(tick, y)"),
            ("wide-band", "element", "0000",
             (("band", "static", 6),), (), "y ? band + 5 : band + x"),
            ("faded-tick", "element", "?",
             (("scale", "static", 5),),
             (("tick", "scale + 3"),), "unbound(tick)"),
            ("past-rim", "element", "?",
             (("rim", "static", 2),),
             (("end", "rim + 2"),), "step(end, y) - y"),
        ),
        "heldout": (
            # Offsets change the position but preserve the diagonal choice.
            ("diagonal-fold", "automatic", "1001",
             (("kite", "local", 4), ("tile", "static", 5)),
             (("base", "x == y ? kite : tile"), ("pin", "step(base, x)")),
             "pin + y"),
            ("layered-corner", "automatic", "0100",
             (("wing", "local", 2), ("spine", "static", 3)),
             (("bend", "y ? wing : spine"),), "x ? spine + 2 : step(bend, y)"),
            # The local branch of bend is never selected by the final read.
            ("paired-corner", "automatic", "0000",
             (("flap", "local", 3), ("panel", "static", 4)),
             (("bend", "x ? flap : panel"),), "x ? panel + y : bend"),
            ("parallel-strips", "automatic", "0000",
             (("strip", "static", 5), ("rail", "static", 7)),
             (("join", "y ? strip + 3 : rail + 4"), ("pin", "join - x")),
             "step(pin, y)"),
            ("hidden-crease", "automatic", "?",
             (("fold", "local", 5), ("rail", "static", 2)),
             (("pin", "fold + y"),), "x ? unbound(pin) : rail"),
            ("narrow-flap", "automatic", "?",
             (("flap", "local", 1), ("page", "static", 4)),
             (("base", "x ? flap : page"),), "step(base, 2) - 1"),

            # The same offset 2 reaches the end only on the shorter strip.
            ("unequal-strips", "element", "0110",
             (("strip", "static", 3), ("bar", "static", 2)),
             (("base", "x == y ? strip : bar"),), "step(base, 2)"),
            ("receding-tip", "element", "1000",
             (("beam", "static", 6),),
             (("edge", "step(beam, 6)"), ("pin", "edge - y")), "pin - x"),
            # When x is set the final step backs away from the end.
            ("folded-tip", "element", "0000",
             (("tip", "static", 4),),
             (("dot", "step(tip, 3) + x"),), "x ? dot - 1 : dot - y"),
            ("inner-rails", "element", "0000",
             (("rail", "static", 4), ("arc", "static", 6)),
             (("mark", "y ? rail + 2 : arc + 4"),), "step(mark, x)"),
            ("blurred-axis", "element", "?",
             (("axis", "static", 7),),
             (("dot", "step(axis, 6)"),), "x == y ? dot + 1 : unbound(dot)"),
            # Only 11 crosses the end before the last subtraction.
            ("overshot-dot", "element", "?",
             (("line", "static", 3),),
             (("dot", "line + 2"), ("tick", "step(dot, x)")), "(tick + y) - y"),
        ),
    }
