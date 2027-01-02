"""Hand counts (arrivals, missing writes) for a local drawing tone.

Integers mean explicit writes, including zero. A branch is a zero test,
its true arm and its false arm. The suffix 1 denotes a nonzero input.
"""


def cards():
    stop, show = ("return",), ("emit",)
    return {
        "calibration": [
            ("single-edge", (("x0", (1,), ()), "emit"), (4, 2)),
            ("overlap", (("x1", (2,), ()), ("y0", (3,), ()), "emit"), (4, 1)),
            ("inner-dot", (("y1", (("x0", (4,), ()),), ()), "emit"), (4, 3)),
            ("plain-zero", (0, "emit"), (4, 0)),
            ("two-shades", (("x1", (3,), (5,)), "emit"), (4, 0)),
            ("closed-edge", (("y0", stop, (2,)), "emit"), (2, 0)),
            ("mist-color", (("x0", (2,), ("mist",)), "emit"), None),
        ],
        "heldout": [
            ("skip-corner", (("x0", (3,), (("y1", stop, ()),)), "emit"), (3, 1)),
            ("narrow-frame", (("x1", (("y0", (4,), ()), "emit"), ()),), (2, 1)),
            ("opposite-side", (("x0", (1,), ()), ("x1", show, ())), (2, 2)),
            ("paired-colors", (("y0", (0,), ()), ("y1", (4,), ()), "emit"), (4, 0)),
            ("fresh-coat", (2, ("x0", (5,), ()), ("y1", stop, ()), "emit"), (2, 0)),
            ("shared-gate", (("x1", (("y0", (6,), stop),), ()), ("x1", show, ())), (1, 0)),
            ("blurred-edge", (1, ("y1", ("blur",), ()), ("x0", show, ())), None),
        ],
    }
