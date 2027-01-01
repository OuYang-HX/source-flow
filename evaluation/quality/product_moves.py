"""Hand-labelled studio grid moves for independent x, y in 1..4.

Move margins measure space to the first and last cells after displacement.
Scale margins compare a three-pixel grid to the painted length in both
directions. Each coordinate is minimized separately over the same inputs.
"""

from .linear_cases import _Drawing, _Helper


def cards():
    return {
        ("move", "calibration"): (
            _Drawing("brush-back", (-13, 9), "x y", "3, 0 - x * y, 12"),
            _Drawing("stripe-tip", (2, -2), "x y", "x, x * y, 19"),
            _Drawing("return-to-row", (1, 12), "x y", "tile, y - tile, 17",
                     bindings=(("tile", "x * y"),)),
            _Drawing("left-trim", (1, 1), "x y", "edge, 0 - x * y, edge + 1",
                     bindings=(("edge", "(x + 1) * y"),)),
            _Drawing("square-stamp", None, "x y", "y, x * x, 24"),
            _Drawing("brush-fraction", None, "x y", "x, 8 / y, 15"),
        ),
        ("move", "heldout"): (
            _Drawing("panel-shift", (-2, 2), "x y", "ink + 1, x - y - ink, ink + 3",
                     bindings=(("ink", "panel(x, y)"),),
                     helpers=(_Helper("panel", "a b", "a * b"),)),
            _Drawing("corner-dot", (4, -1), "x y", "2, reach - 2, 25",
                     bindings=(("reach", "(x + 1) * (y + 1)"),)),
            _Drawing("last-dash", (1, 0), "x y", "dot, shift, dot + 1",
                     bindings=(("dot", "x * y"), ("shift", "y * x - dot"))),
            _Drawing("first-dash", (0, 17), "x y", "x * y, rewind(x, y), 18",
                     helpers=(_Helper("rewind", "a b", "0 - area", (("area", "a * b"),)),)),
            _Drawing("folded-line", None, "x y", "x + 1, stroke, 23",
                     bindings=(("stroke", "(y + 1) * y"),)),
            _Drawing("split-ribbon", None, "x y", "y, half(x), 14",
                     helpers=(_Helper("half", "a", "(a + 2) / 2"),)),
        ),
        ("scale", "calibration"): (
            _Drawing("short-tile", (1, -16), "x y", "x * y, 2 * x * y"),
            _Drawing("extra-dot", (-1, 1), "x y", "cells, cells * 3 + 1",
                     bindings=(("cells", "x * y"),)),
            _Drawing("pixel-grid", (0, 0), "x y", "x * y, 3 * (x * y)"),
            _Drawing("triple-patch", (0, 0), "x y", "patch, patch + patch + patch",
                     bindings=(("patch", "(x + 1) * y"),)),
            _Drawing("square-line", None, "x y", "x * x, 3 * y"),
            _Drawing("thin-line", None, "x y", "x, 12 / y"),
        ),
        ("scale", "heldout"): (
            _Drawing("uneven-stripe", (-3, -3), "x y", "band, pixels + x - y",
                     bindings=(("band", "(x + 2) * y"), ("pixels", "3 * band"))),
            _Drawing("missing-border", (3, -12), "x y", "x * (y + 1), paintRow(x, y)",
                     helpers=(_Helper("paintRow", "a b", "3 * a * b"),)),
            _Drawing("framed-grid", (0, 0), "x y", "(x + 1) * (y + 1), 3 * total",
                     bindings=(("total", "x * y + x + y + 1"),)),
            _Drawing("reversed-panel", (0, 0), "x y", "x * y + 2, expand(y, x)",
                     helpers=(_Helper("expand", "a b", "6 + 3 * tiles", (("tiles", "a * b"),)),)),
            _Drawing("round-stamp", None, "x y", "area, 3 * y",
                     bindings=(("span", "x + 1"), ("area", "span * span"))),
            _Drawing("half-patch", None, "x y", "x * y, pixels / 2",
                     bindings=(("pixels", "6 * x * y"),)),
        ),
    }
