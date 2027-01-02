"""Hand counts (arrivals, unwritten arrivals) before the final drawing call.

Each tuple is a zero predicate, its true arm and its false arm. The suffix
0 means zero and 1 means nonzero. None marks an unresolved assignment.
"""


def cards():
    ink, blank, stop = ("ink",), ("blank",), ("return",)
    return {
        "calibration": (
            ("single-wash", (("x0", ink, ()),), (4, 2)),
            ("corner", (("x1", (("y0", ink, ()),), ()),), (4, 3)),
            ("short-border", (("y1", stop, ()), ("x1", ink, ())), (2, 1)),
            ("full-wash", (("y0", ink, blank),), (4, 0)),
            ("paired-stripes", (("x0", ink, ()), ("x1", blank, ())), (4, 0)),
            ("trim-edge", (("y0", ink, ()), ("y1", stop, ())), (2, 0)),
            ("mist", (("x0", ("mist",), ink),), None),
        ),
        "heldout": (
            ("cross-strokes", (("y1", blank, ()), ("x0", ink, ())), (4, 1)),
            ("lost-stroke", (("x1", ink, ()), ("x1", stop, ())), (2, 2)),
            ("trimmed-corner", (("y0", (("x1", stop, ()),), ink),), (3, 1)),
            ("layered-frame", (("x0", (("y1", blank, stop),), ink),), (3, 0)),
            ("rim", (("y1", stop, ()), ("x0", stop, ()), ("x1", blank, ())), (1, 0)),
            ("second-pass", (("x1", (("y0", ink, ()),), blank), ("y1", ink, ())), (4, 0)),
            ("blur", (("y0", stop, ()), ("x0", ink, ("blur",))), None),
        ),
    }
