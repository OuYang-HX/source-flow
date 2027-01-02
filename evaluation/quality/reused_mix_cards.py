"""Hand labels for retaining a computed pigment mix.

Each row supplies the prefix, companion return term, selected term and coverage.
The companion keeps each drawing local in use even in Go.
"""


def cards():
    return {
        "calibration": [
            ("same-sum", ("a = x + y",), "a", "x + y", "all"),
            ("flip-factors", ("a = y * x",), "a", "x * y", "all"),
            ("copy-source", ("a = x", "b = a - y"), "b", "x - y", "all"),
            ("saved-blend", ("a = y + 2", "b = a", "a = x"), "a + b", "2 + y", "all"),
            ("reverse-difference", ("a = y - x",), "a", "x - y", "none"),
            ("lost-blend", ("a = x + y", "a = 3"), "a", "y + x", "none"),
            ("move-source", ("a = x", "b = a * y", "a = 1"), "b", "a * y", "none"),
            ("different-tree", ("a = 2 * (x + y)",), "a", "2 * x + 2 * y", "none"),
            ("cloud-tint", ("a = x + y", "mist(a)"), "a", "x + y", None),
            ("cloud-paper", ("wash(x)", "a = x - y"), "a", "x - y", None),
        ],
        "heldout": [
            ("join-shades", ("a = 0", ("x > 1", ("a = x + y",), ("a = y + x",))),
             "a", "x + y", "all"),
            ("alternate-holder", ("a = x * y", "b = 0", ("y < 2", ("b = a", "a = 1"), ())),
             "a + b", "y * x", "all"),
            ("moving-shade", ("a = x", ("x != 0", ("a = y",), ()), "b = a + 1"),
             "b", "1 + a", "all"),
            ("layered-pair", ("a = x + 2", "b = a * y", ("y >= 1", ("a = 0",), ())),
             "a + b", "y * (2 + x)", "all"),
            ("one-reset", ("a = x - y", ("x == 0", ("a = 2",), ())),
             "a", "x - y", "partial"),
            ("wrong-order", ("a = 1", ("y > 0", ("a = x - y",), ("a = y - x",))),
             "a", "y - x", "partial"),
            ("both-reset", ("a = y * x", ("x < 1", ("a = x",), ("a = y",))),
             "a", "x * y", "none"),
            ("ungrouped-strip", ("a = x + y", "b = a + 2", ("y == 1", ("b = 2 + a",), ())),
             "b", "x + (y + 2)", "none"),
            ("blur-edge", ("a = x * y", ("x < 2", ("a = y",), ()), "glaze(a)"),
             "a", "x * y", None),
            ("blur-copy", ("a = x + 1", "b = a", "shade(b)", "a = y"),
             "a + b", "1 + x", None),
        ],
    }
