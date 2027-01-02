"""Title, independent callers, optional relay, paint exit tests and hand counts.

Each caller or relay gives an optional early return followed by its actuals.
Each root gets its own two picks. Counts are totals over all roots.
"""


def cards():
    return {
        "calibration": [
            ("plain-strip", ((None, "a", "b"),), None, (), (4, 2)),
            ("reverse-edge", (("none a", "b", "a"),), None, ("none q",), (2, 1)),
            ("paired-tip", (("some b", "a", "a"),), None, ("none q",), (1, 0)),
            ("checked-tip", (("none b", "b", "a"),), None, (), (2, 0)),
            ("mist-transfer", ((None, "mist(a)", "b"),), None, (), None),
        ],
        "heldout": [
            ("turned-stroke", ((None, "b", "a"),), ("some u", "v", "u"),
             ("some q",), (2, 1)),
            ("two-panels", (("none a", "a", "b"), ("none b", "a", "b")),
             None, ("none q",), (3, 1)),
            ("shared-ink", (("none a", "a", "b"),), ("none u", "v", "v"),
             ("none q",), (1, 0)),
            ("joined-frames", (("none b", "a", "b"), ("none a", "b", "a")),
             ("some u", "v", "u"), ("none p", "some q"), (2, 0)),
            ("blur-relay", ((None, "a", "b"),), ("none u", "blur(v)", "u"),
             ("none q",), None),
        ],
    }
