"""Hand-labelled canvas margins for independent integer coordinates 1 through 4.

The left edge is included and the right edge excluded. Each ordinary margin
is affine in either coordinate when the other is fixed, so its extrema occur
at corners of the input rectangle. A zero margin still fits.
"""

from .linear_cases import _Drawing, _Helper


def cards():
    return {
        ("left-edge", "calibration"): (
            _Drawing("left-grid", (-4, 11), "x y", "x * y, 5"),
            # Margin (x - 2)(y - 2) reaches its minimum at opposite corners.
            _Drawing("left-crossing", (-2, 4), "x y", "x * y + 4, 2 * x + 2 * y"),
            _Drawing("left-strip", (0, 3), "x y", "(x + 1) * y, x * y + 1"),
            _Drawing("left-frame", (4, 22), "x y", "(x + 2) * (y + 1), x + y"),
            _Drawing("left-square", None, "x y", "x * x, y + 1"),
            _Drawing("left-ratio", None, "x y", "x + 2, 8 / y"),
        ),
        ("left-edge", "heldout"): (
            _Drawing("left-offsets", (-3, 3), "x y", "base + x, base + y",
                     bindings=(("base", "x * y"),)),
            _Drawing("left-fixed-pin", (-7, 11), "x y", "13, rim(x, y)",
                     helpers=(_Helper("rim", "a b", "(a + 1) * b"),)),
            _Drawing("left-inner-grid", (0, 9), "x y", "dot, x + y",
                     bindings=(("dot", "tile(y, x) + 1"),),
                     helpers=(_Helper("tile", "a b", "a * b"),)),
            _Drawing("left-parallel", (4, 4), "x y", "guide + 6, guide + 2",
                     bindings=(("guide", "(x + 1) * (y + 2)"),)),
            _Drawing("left-square-guide", None, "x y", "x + 5, span * span",
                     bindings=(("span", "y + 1"),)),
            _Drawing("left-divided-rail", None, "x y", "12 / width, y",
                     bindings=(("width", "x + 1"),)),
        ),
        ("right-edge", "calibration"): (
            _Drawing("right-grid-limit", (-7, 8), "x y", "x * y, 10"),
            _Drawing("right-column", (-3, 3), "x y", "(x + 1) * y, x * y + x + 1"),
            _Drawing("right-double-panel", (0, 12), "x y", "x * y + x, 2 * (x * y) + 1"),
            _Drawing("right-border", (2, 8), "x y", "x * y, (x + 1) * (y + 1)"),
            _Drawing("right-square-limit", None, "x y", "x + 3, y * y"),
            _Drawing("right-ratio-pin", None, "x y", "9 / x, y + 4"),
        ),
        ("right-edge", "heldout"): (
            _Drawing("right-extra-row", (-1, 2), "x y", "band + y, band + 4",
                     bindings=(("band", "x * y"),)),
            _Drawing("right-wide-frame", (-3, 3), "x y", "x * y + 5, frame(y, x)",
                     helpers=(_Helper("frame", "a b", "width * a + 1",
                                      (("width", "b + 2"),)),)),
            _Drawing("right-last-dot", (0, 18), "x y", "dot, 21",
                     bindings=(("dot", "(y + 1) * x"),)),
            _Drawing("right-spare-slot", (1, 1), "x y", "line, line + 2",
                     bindings=(("line", "row(x, y)"),),
                     helpers=(_Helper("row", "a b", "a * b + a"),)),
            _Drawing("right-square-inset", None, "x y", "pad * pad, y + 8",
                     bindings=(("pad", "x + 2"),)),
            _Drawing("right-divided-canvas", None, "x y", "x, 16 / rows",
                     bindings=(("rows", "y + 1"),)),
        ),
    }
