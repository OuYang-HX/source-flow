"""Initial brush tone, following statements and hand-labelled declaration scope.

An if tuple contains its condition and two explicit statement sequences.
The new prefix declares a second local, outside the marked declaration.
"""


def cards():
    mark = "return brush"
    plain = "return 0"
    return {
        "calibration": [
            ("single-stroke", "2", (("x > 0", (mark,), ()), plain), "narrower"),
            ("other-arm", "3", (("x == 1", (plain,), (mark,)),), "narrower"),
            ("darken-tone", "1", (("x < 2", ("brush = brush + 1", mark), ()), plain), "narrower"),
            ("paired-stroke", "4", (("x != 0", ("return brush + brush",), ()), "return x"), "narrower"),
            ("full-board", "1", (mark,), "current"),
            ("tone-test", "2", (("brush > 1", ("return x",), ()), plain), "current"),
            ("two-arms", "3", (("x < 0", (mark,), ("return brush + 1",)),), "current"),
            ("late-read", "5", (("x > 1", ("brush = 2",), ()), mark), "current"),
            ("mist-tone", "mist(x)", (("x > 2", (mark,), ()), plain), "unknown"),
            ("wash-tone", "wash(x)", (mark,), "unknown"),
        ],
        "heldout": [
            ("inner-tip", "2", (("x >= 0", (("x < 3", (mark,), ()),), ()), plain), "narrower"),
            ("inner-test", "3", (("x < 1", (("brush == 3", (mark,), ()),), ()), "return x"), "narrower"),
            ("shared-edge", "4", (("x > 0", (("x > 2", ("brush = 1",), ()), mark), ()),
                                  plain), "narrower"),
            ("paper-copy", "1", (("x == 0", ("return x",),
                                  ("new edge = brush", "return edge + brush")),), "narrower"),
            ("separate-gates", "5", (("x < 0", (mark,), ()), ("x > 1", ("return brush - 1",), ()),
                                     plain), "current"),
            ("outer-copy", "4", ("new edge = brush", ("x > 1", ("return edge",), ()), mark), "current"),
            ("opposite-arms", "3", (("x > 0", (("x > 2", (mark,), ()),),
                                     ("return brush + 2",)), plain), "current"),
            ("outer-write", "2", ("brush = 4", ("x != 1", (mark,), ()), plain), "current"),
            ("blur-edge", "blur(x)", (("x < 1", ("return x",), ("brush = brush + 1", mark)),), "unknown"),
            ("mix-tip", "mix(x)", (("x > 0", (("x == 2", (mark,), ()),), ()), plain), "unknown"),
        ],
    }
