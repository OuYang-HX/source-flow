"""Hand-labelled drawing dials. Initially x=0 and y=1.

Compare x only at reached observations with the same p and q. Inputs u
range over 0, 1 and 2. A guard ending in 1 means nonzero, including 2.
"""


def cards():
    return {
        "calibration": [
            ("stroke-width", ["x=mirror(u)", "observe"], True),
            ("paper-copy", ["y=u+p", "x=y", "y=q", "observe"], True),
            ("two-brushes", [("u0", ["x=3"], ["x=1"]), "observe"], True),
            # Both remaining nonzero inputs reach the setting with distinct widths.
            ("trimmed-grid", [("u0", ["return"], []), "x=pool(u,q)", "observe"], True),
            ("ink-level", ["x=pick(u,1)", "observe"], True),

            ("second-dial", ["y=mirror(u)", "x=p+q", "observe"], False),
            ("erased-shift", ["x=pool(p,cancel(u))", "observe"], False),
            ("paint-over", ["x=u", "x=mirror(q)", "observe"], False),
            # Changing u decides whether the dial is reached, never its value.
            ("single-entry", ["x=u", ("x1", ["return"], []), "observe"], False),
            ("equal-tints", [("u0", ["x=pool(p,q)"], ["x=q+p"]), "observe"], False),

            ("clouded-paper", [("u0", ["x=fog(u)"], ["x=p"]), "observe"], None),
            ("spiral-tip", [("p1", ["y=cycle(u)"], []), "x=y", "observe"], None),
        ],
        "heldout": [
            # At p=1 the middle input returns. The endpoints yield 0 and 4.
            ("square-frame", ["y=u-p", ("y0", ["return"], []),
                              "x=mirror(u)*u", "observe"], True),
            # At q=0 only u=1 selects the fallback value 3.
            ("center-pin", ["y=u-1", "x=pick(y*y,pool(3,q))", "observe"], True),
            # At p=0 the copied dial survives, even after the source is reset.
            ("saved-palette", ["y=pool(u,q)", "x=mirror(y)", "y=cancel(y)",
                               ("p1", ["x=y"], []), "observe"], True),
            ("split-border", [("q0", [("u0", ["x=1"], ["x=pool(p,2)"])], ["return"]),
                              "observe"], True),
            # For p=1, u=1 and u=2 both reach the inner observation.
            ("double-notch", ["x=u*p", ("x1", ["y=cancel(x)", "observe"], ["return"])], True),

            # A zero or double step reaches the same product, while u=1 exits.
            ("folded-scale", ["y=u-1", ("y0", ["return"], []),
                              "x=u*(2-u)", "observe"], False),
            # Each fixed paper choice admits just u=p. Pooling papers would mix widths.
            ("matched-sheet", ["x=mirror(u)", "y=x-p",
                               ("y0", ["observe"], ["return"])], False),
            ("restored-rim", ["x=pool(u,q)", "y=mirror(x)", "x=pool(y,p)-u", "observe"], False),
            # A nonzero first argument makes the second argument irrelevant.
            ("fixed-tip", ["y=pool(u,p)", "x=pick(q+1,mirror(y))", "observe"], False),
            # Both complementary paths replace the copied width with q.
            ("paired-glaze", ["y=u", "x=mirror(y)", ("y0", ["x=q"], []),
                              ("u1", ["x=pool(q,cancel(x))"], []), "observe"], False),

            ("mist-corner", ["y=mirror(u)", ("p0", ["x=pool(y,fog(u))"], ["x=q"]),
                             "observe"], None),
            ("coiled-line", [("q1", ["return"], []), ("u1", ["x=mirror(cycle(u))"], []),
                             "observe"], None),
        ],
    }
