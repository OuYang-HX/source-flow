"""Name, integer selector, ordered (label, actions) arms and hand count.

None as a label is default. An empty action tuple is a bare label.
The final count is over the six brush numbers 0 through 5 inclusive.
"""


def cards():
    mark = ("tone = 1",)
    add = ("tone = tone + 2",)
    stop = ("tone = 3", "break")
    leave = ("return 2",)
    end = ("break",)
    return {
        ("gap", "calibration"): [
            ("two-pins", "x", ((0, stop), (3, leave)), 4),
            ("even-chips", "x % 2", ((0, stop),), 3),
            ("omit-tip", "x + 1", ((1, leave), (2, stop), (3, end), (4, stop), (5, leave)), 1),
            ("sparse-ladder", "x * 2", ((1, leave), (2, stop), (6, end)), 4),
            ("full-pair", "x % 2", ((1, leave), (0, stop)), 0),
            ("extra-band", "x", ((4, leave), (None, stop)), 0),
            ("three-chips", "x % 3", ((0, end), (2, stop), (1, leave)), 0),
            ("one-tint", "x - x", ((0, stop),), 0),
            ("blur-pair", "blur(x)", ((0, leave), (2, end)), None),
            ("haze-strip", "haze(x)", ((1, stop),), None),
        ],
        ("gap", "heldout"): [
            ("offset-pair", "(x + 1) % 4", ((1, stop), (2, leave)), 2),
            ("double-steps", "(x * 2) % 4", ((0, leave), (1, end), (3, stop)), 3),
            ("reverse-strip", "5 - x", ((4, end), (0, stop), (5, leave)), 3),
            ("stray-edge", "(x % 3) + 2", ((0, end), (2, stop), (4, leave)), 2),
            ("folded-steps", "(x * 3) % 6", ((3, stop), (0, leave)), 0),
            ("full-shift", "2 + (x % 2)", ((2, end), (3, stop)), 0),
            ("middle-wash", "x + 2", ((2, stop), (None, end), (6, leave)), 0),
            ("reverse-pair", "(5 - x) % 2", ((1, stop), (0, leave), (5, end)), 0),
            ("hidden-edge", "mist(x)", ((2, end), (4, stop), (0, leave)), None),
            ("cloud-chip", "cloud(x)", ((3, mark), (5, end)), None),
        ],
        ("cross", "calibration"): [
            ("single-bridge", "x", ((2, mark), (3, stop)), 1),
            ("odd-paint", "x % 2", ((1, add), (0, leave)), 3),
            ("into-fill", "x % 3", ((2, mark), (None, stop)), 2),
            ("long-band", "x", ((1, mark), (2, add), (3, leave)), 2),
            ("separate-pots", "x", ((0, stop), (1, mark)), 0),
            ("empty-label", "x % 2", ((0, ()), (1, stop)), 0),
            ("early-pigment", "x", ((3, leave), (4, add)), 0),
            ("past-palette", "x", ((7, mark), (1, stop)), 0),
            ("fog-step", "fog(x)", ((2, mark), (5, stop)), None),
            ("unknown-tip", "x", ((3, ("tone = mist(x)",)), (1, leave)), None),
        ],
        ("cross", "heldout"): [
            ("brush-cut", "x % 2", ((0, (("x < 2", end, mark),)), (1, stop)), 2),
            ("wide-fill", "x", ((None, add), (1, stop), (4, leave)), 4),
            ("linked-rim", "x % 3", ((0, ()), (1, add), (2, end)), 4),
            ("return-tip", "x % 3", ((2, (("x > 3", leave, add),)), (0, mark)), 1),
            ("two-stops", "x % 2", ((1, (("x > 2", leave, end),)), (0, add)), 0),
            ("closed-rim", "x % 3", ((0, ()), (1, stop), (2, mark)), 0),
            ("tucked-tail", "x % 2", ((0, end), (1, leave), (None, mark), (4, stop)), 0),
            ("short-half", "x % 3", ((1, ("tone = 2", ("x < 5", end, add))), (0, leave)), 0),
            ("hidden-pair", "wash(x)", ((0, ()), (1, mark), (2, leave)), None),
            ("opaque-fill", "x % 2", ((0, (("x < 3", ("tone = blur(x)",), end),)), (1, mark)), None),
        ],
    }
