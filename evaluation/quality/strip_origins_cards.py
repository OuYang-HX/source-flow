"""Name, left initializer, right initializer, updates and hand origin trace.

Trace order is 00, 10, 01, 11 for (x nonzero, y nonzero). A dash skips
the observation. One denotes distinct strips and zero denotes one strip.
"""


def cards():
    return {
        "calibration": [
            ("matching-colors", "base", "other", (), "1111"),
            ("separate-ends", "&other[1]", "base + 4", (), "1111"),
            ("alternate-strip", "base", "left + 2",
             (("x1", ("right = other",), ()),), "0101"),
            ("move-start", "other + 1", "other + 3",
             (("y0", ("left = &base[1]",), ()),), "1100"),
            ("same-strip", "base", "&base[3]", (), "0000"),
            ("reverse-offset", "other + 4", "left - 2", (), "0000"),
            ("copy-end", "base + 1", "other", ("right = left",), "0000"),
            ("same-edges", "base + 2", "base",
             (("x0", ("right = &base[4]",), ("right = left - 1",)),), "0000"),
            ("fog-end", "base", "mist(base)", (), "?"),
            ("blur-start", "other", "left", ("left = blur(left)",), "?"),
        ],
        "heldout": [
            ("two-switches", "base", "left",
             (("x1", ("left = other + 1",), ()), ("y1", ("right = &other[3]",), ())), "0110"),
            ("trim-corner", "base + 2", "other + 2",
             (("x0", ("return",), ()), ("y1", ("right = left + 1",), ())), "-1-0"),
            ("saved-end", "base + 1", "left + 2",
             (("x1", (("y0", ("left = other",), ()),), ()), "right = right - 1"), "0100"),
            ("split-margin", "other", "base + 4",
             (("y0", ("left = right - 2",), ("right = left + 2",)),
              ("x0", ("left = base",), ())), "0010"),
            ("paired-turn", "base", "left + 1",
             (("x0", ("left = other",), ()), ("x0", ("right = other + 4",), ())), "0000"),
            ("leave-margin", "other", "base",
             (("y1", ("return",), ("right = left + 3",)),), "00--"),
            ("joined-strip", "base + 1", "other + 2",
             (("x1", ("right = left + 2",), ("left = right - 2",)), "left = left + 1"), "0000"),
            ("skip-changed", "other + 3", "left - 1",
             (("y0", ("left = base",), ()), ("y0", ("return",), ())), "--00"),
            ("haze-corner", "base", "left + 2",
             (("x1", ("right = wash(left)",), ("right = left",)),), "?"),
            ("lost-edge", "other + 3", "other",
             (("y0", ("return",), ()), "left = tint(right)"), "?"),
        ],
    }
