"""Drawing calls in main, bridge and leaf order. Traces follow pq = 00..11.

Only the exception crossing the focused call can score a one. A fresh
throw in main has a different identity, even when the class is the same.
"""


def cards():
    return {
        "calibration": [
            ("ink-band",
             [("finally", ["focus"], [("p0", ["return"], [])])],
             ["leaf pq"], ["throw"], "0011"),
            ("wet-edge",
             ["focus"],
             [("finally", ["leaf pq"], [("q1", ["return"], [])])],
             ["throw"], "1010"),
            ("folded-tip",
             [("catch", ["focus"], ["again"])],
             ["leaf qp"],
             [("finally", [("p0", ["throw"], [])], [("q1", ["return"], [])])], "1000"),
            ("skipped-panel",
             [("q0", ["return"], []), ("finally", ["focus"], [("p1", ["throw"], [])])],
             ["leaf pp"], ["throw"], "-1-0"),
            ("double-stroke",
             [("finally", ["focus"], [("q0", ["return"], [])])],
             [("catch", ["leaf pq"], ["again"])],
             [("p1", ["throw"], [])], "0001"),

            ("closed-jar",
             [("finally", ["focus"], ["return"])],
             ["leaf pq"], ["throw"], "0000"),
            # The cleanup throws a new exception on every row.
            ("fresh-paint",
             [("finally", ["focus"], ["throw"])],
             ["leaf qp"], ["throw"], "0000"),
            ("caught-splash",
             [("catch", ["focus"], ["return"])],
             [("finally", ["leaf pq"], [("p0", ["return"], [])])],
             ["throw"], "0000"),
            ("clean-frame",
             [("p1", ["return"], []), "focus"],
             ["leaf q0"], [("finally", ["throw"], ["return"])], "00--"),
            ("flat-ribbon",
             [("finally", ["focus"], [("p0", ["return"], [])])],
             ["leaf pq"], [("p0", ["throw"], [])], "0000"),

            ("hazy-line",
             [("finally", ["focus"], [("q1", ["unknown"], [])])],
             ["leaf pq"], ["throw"], "?"),
            ("mist-dot",
             ["focus"], [("finally", ["leaf qp"], [("p0", ["return"], [])])],
             [("p1", ["unknown"], ["throw"])], "?"),
        ],
        "heldout": [
            # Of the rethrows, only p=0 survives cleanup and q=1 passes the handler.
            ("layered-wash",
             [("catch", [("finally", ["focus"], [("p1", ["return"], [])])],
               [("q1", ["again"], ["return"])])],
             [("catch", ["leaf qp"], ["again"])], ["throw"], "0100"),
            ("painted-knot",
             [("finally", [("p1", ["focus"], ["return"])], [("q0", ["throw"], [])])],
             ["leaf q1"], [("p1", ["throw"], [])], "--01"),
            # The two leaf calls cover complementary values of the first input.
            ("twin-shades",
             [("finally", ["focus"], [("q1", ["return"], [])])],
             ["leaf p0", "leaf p1"],
             [("p0", [("q0", ["throw"], [])], [("q1", ["throw"], [])])], "1010"),
            ("paper-fan",
             [("q1", ["return"], []), ("catch", ["focus"], ["again"])],
             [("finally", ["leaf qp"], [("p0", ["return"], [])])],
             [("q1", ["throw"], [])], "0-1-"),
            ("golden-rim",
             [("finally", [("catch", ["focus"], [("p0", ["again"], ["throw"])])],
               [("q0", ["return"], [])])],
             ["leaf pq"], [("catch", ["throw"], ["again"])], "0100"),

            # The inner cleanup replaces the exception. Rethrowing that replacement
            # does not restore the identity observed at focus.
            ("new-pigment",
             [("catch", [("finally", ["focus"], ["throw"])], ["again"])],
             ["leaf q1"], ["throw"], "0000"),
            ("short-brush",
             [("finally", [("catch", ["focus"], ["again"])], [("q0", ["return"], [])])],
             ["leaf qp"], [("p0", ["throw"], [])], "0000"),
            ("distant-hue",
             [("p0", ["focus"], ["throw"])],
             [("catch", ["leaf pq"], ["return"])],
             [("finally", ["throw"], [("q1", ["return"], [])])], "00--"),
            ("covered-patch",
             [("finally", ["focus"], [("p1", ["throw"], [])])],
             [("finally", ["leaf pp"], [("p0", ["return"], [])])],
             ["throw"], "0000"),
            ("trimmed-corner",
             [("q0", ["return"], []), ("catch", ["focus"], ["throw"])],
             ["leaf qp"], [("finally", ["throw"], [("q0", ["return"], [])])], "-0-0"),

            ("blurred-fan",
             [("catch", ["focus"], ["again"])],
             [("finally", ["leaf pq"], [("q1", ["unknown"], [])])],
             [("p1", ["throw"], [])], "?"),
            ("faint-stencil",
             [("finally", ["focus"], [("p1", ["throw"], [])])],
             [("catch", ["leaf q0"], ["unknown"])],
             [("p0", ["throw"], [])], "?"),
        ],
    }
