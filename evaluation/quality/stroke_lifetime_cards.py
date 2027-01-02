"""Name, initial brush value, paths after initialization, hand-labelled usage."""


def cards():
    read = "return brush"
    return {
        "calibration": [
            ("plain-reset", "x", ("brush = 2", read), "never"),
            ("swap-pigment", "3", ("brush = x", read), "never"),
            ("two-tones", "x", (("x < 0", ("brush = 1",), ("brush = 2",)), read), "never"),
            ("early-stop", "1", (("x == 0", ("return 0",), ()), "brush = x", read), "never"),
            ("simple-mark", "x", (read,), "must"),
            ("test-pigment", "x", (("brush > 0", ("return 1",), ()), "return 0"), "must"),
            ("partial-reset", "2", (("x > 0", ("brush = x",), ()), read), "may"),
            ("skip-paint", "x", (("x != 1", ("return 2",), ()), read), "may"),
            ("mist-action", "x", ("mist(x)", read), None),
            ("loop-edge", "2", (("while x > 0", (read,), ()), "return 0"), None),
        ],
        "heldout": [
            ("reset-before-test", "x", ("brush = 3", ("brush < 2", ("return x",), ()),
                                         "return 0"), "never"),
            ("branch-exit", "4", (("x > 1", ("brush = x", read), ("return 0",)),), "never"),
            ("two-gates", "x", (("x < 0", ("return 1",), ()), ("x > 2", ("return 2",), ()),
                                 "brush = 0", read), "never"),
            ("layered-reset", "1", (("x == 0", ("brush = 3",),
                                     (("x < 0", ("return 2",), ()), "brush = x")), read), "never"),
            ("blend-in-place", "2", ("brush = brush + 1", read), "must"),
            ("split-reads", "3", (("x < 0", ("return brush - 1",), ("return brush + 1",)),), "must"),
            ("inner-choice", "x", (("x > 0", (("x == 2", ("brush = 0",), ()),),
                                     ("return 1",)), read), "may"),
            ("test-backup", "x", (("x == 1", ("brush = 3",), ()),
                                   ("brush > 2", ("return 2",), ()), "return 1"), "may"),
            ("hidden-wash", "3", ("wash(x)", ("x > 0", ("brush = 1",), ()), read), None),
            ("loop-fill", "x", (("while x < 2", ("brush = 3", read), ()), read), None),
        ],
    }
