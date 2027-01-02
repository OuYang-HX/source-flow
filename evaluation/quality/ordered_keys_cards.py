"""Name, optional local paint key, three key expressions, colliding inputs.

A local plan gives the initial value of a, its guard and the replacement.
None in the last field reserves an unresolved call.
"""


def cards():
    every = (-3, -2, -1, 0, 1, 2, 3)
    return {
        "calibration": [
            ("matching-ends", None, ("x", "1", "x"), every),
            ("fixed-stops", None, ("x", "0", "2"), (0, 2)),
            ("crossing-tints", None, ("x", "x + 1", "3 - x"), (1,)),
            ("triple-center", None, ("x", "0 - x", "0"), (0,)),
            ("numbered-strips", None, ("1", "2", "3"), ()),
            ("beyond-rim", None, ("4", "x", "5"), ()),
            ("adjacent-tones", None, ("x - 1", "x", "x + 1"), ()),
            ("half-step", None, ("x", "1 - x", "6"), ()),
            ("mist-left", None, ("mist(x)", "1", "2"), None),
            ("wash-center", None, ("x", "wash(x)", "5"), None),
        ],
        "heldout": [
            ("turning-tip", ("x - 1", "x > 0", "x + 1"), ("x", "a", "3"), (2, 3)),
            ("mirror-copy", ("x + 1", "x < 0", "x"), ("a", "x", "5"), (-3, -2, -1)),
            ("folded-ink", ("x", "x < 1", "0 - x"), ("a", "2", "4"), (-2, 2)),
            ("moving-pair", ("x + 1", "x >= 2", "x - 1"), ("x + 1", "x - 1", "a"), every),
            ("separate-tip", ("x + 1", "x < 0", "x - 1"), ("a", "x", "5"), ()),
            ("skip-notch", ("x", "x == 1", "4"), ("1", "a", "5"), ()),
            ("outside-band", ("0", "x <= 0", "1"), ("x", "a", "4"), ()),
            ("shifted-set", ("2 - x", "x != 0", "x + 2"), ("a + 1", "a - 1", "a"), ()),
            ("fog-patch", ("x", "x > 1", "fog(x)"), ("a", "4", "5"), None),
            ("blur-edge", ("1", "x < 0", "2"), ("a", "a + 1", "blur(a)"), None),
        ],
    }
