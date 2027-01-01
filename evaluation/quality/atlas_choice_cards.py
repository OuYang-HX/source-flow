"""Hand-labelled atlas coordinates. Compare only arrivals with the same q."""


def cards():
    return {
        "calibration": [
            # Each coordinate is familiar, but (1, 1) is not an allowed pair.
            ("sliding-column", ["x=u", "observe"], True),
            ("tilted-row", ["y=1 - p", "observe"], True),
            ("paired-dots", ["x=p", "y=x", "observe"], True),
            ("lifted-corner", [
                ("q0", ["return"], []), "y=pool(u, q)", "observe",
            ], True),
            ("folded-cover", [
                ("u1", ["x=mirror(u)", "y=0"], ["y=1"]), "observe",
            ], True),

            ("matching-corners", ["x=p", "y=1 - x", "observe"], False),
            # At each fixed q the same outlying point survives.
            ("fixed-margin", ["x=3", "y=q", "observe"], False),
            ("closed-cover", [
                ("u1", ["return"], []), "x=u", "y=0", "observe",
            ], False),
            ("erased-column", ["x=cancel(u)", "y=mirror(y)", "observe"], False),
            ("outer-tiles", [
                "x=u", "y=1", ("u1", ["y=2", "x=2"], []), "observe",
            ], False),

            ("misty-grid", [("p1", ["x=fog(u)"], []), "observe"], None),
            ("endless-rim", [("u1", ["y=cycle(u)"], []), "observe"], None),
        ],
        "heldout": [
            # The nonzero u branch leaves two distinct points at p = 0.
            ("offset-ridge", [
                ("u0", ["return"], []), "x=pick(p, u)", "y=2", "observe",
            ], True),
            ("crossed-spines", [
                "x=mirror(p)", "y=1 - x",
                ("q1", [("u1", ["y=x"], [])], ["return"]), "observe",
            ], True),
            # At q = 0 the two points are (0, 0) and (2, 0), both outside.
            ("twin-margins", [
                "x=pool(p, p)", "y=cancel(mirror(u))",
                ("q1", ["y=2"], []), "observe",
            ], True),
            ("creased-square", [
                "x=u * (2 - u)", ("x0", ["y=1"], ["y=pick(q, p)"]), "observe",
            ], True),
            ("side-flap", [
                "y=pool(p, q)", ("y0", ["return"], []),
                ("p1", ["x=2"], ["x=mirror(u)"]), "observe",
            ], True),

            # u = 1 maps to (1, 0), while 0 and 2 use the other two tiles.
            ("aligned-triptych", [
                "x=mirror(u)", "y=(x - 1) * (x - 1)",
                ("y0", ["y=0"], [("x0", ["y=1"], ["y=2"])]), "observe",
            ], False),
            # The only arrivals have u = p = 0, regardless of the other paths.
            ("narrow-fold", [
                "x=pool(u, p)", ("x1", ["return"], []), "y=pool(q, 2)", "observe",
            ], False),
            ("painted-over", [
                "x=pick(u, p)", "y=x + q", "x=cancel(y)", "y=3 - q", "observe",
            ], False),
            ("closed-triangle", [
                "y=mirror(p)", ("y0", ["x=1"], ["x=0"]),
                ("q0", [("u1", ["x=2", "y=2"], [])], []), "observe",
            ], False),
            # The return excludes the only branch on which u could change y.
            ("hidden-binding", [
                "x=pick(q, 2)", ("p1", ["y=u", "return"], ["y=mirror(x)"]),
                "observe",
            ], False),

            ("hazy-fold", [
                ("p0", ["x=2"], ["x=pool(fog(u), q)"]), "y=x", "observe",
            ], None),
            ("spiral-index", [
                ("q1", ["return"], []), ("p0", ["x=mirror(cycle(u))"], []),
                "y=p", "observe",
            ], None),
        ],
    }
