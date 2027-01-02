"""Hand-labelled brush handlers. The two properties have separate decks.

Each if contains a predicate, a true arm and an optional false arm.
Structural labels are booleans. Silent labels count input pairs.
"""


def cards():
    mark, stop = ("mark",), ("return",)
    return {
        ("empty", "calibration"): [
            ("plain-panel", (), True),
            ("single-dot", ("dot",), True),
            ("guide-line", ("note", "skip"), True),
            ("double-pause", ("skip", "dot"), True),
            ("place-stroke", mark, False),
            ("leave-panel", stop, False),
            ("bare-choice", (("day", (), None),), False),
            ("margin-stroke", ("dot", "mark"), False),
            ("unknown-wash", ("wash",), None),
            ("unknown-mist", (("wide", ("mist",), None),), None),
        ],
        ("empty", "heldout"): [
            ("two-dots", ("dot", "dot"), True),
            ("layer-guide", ("skip", "note", "skip"), True),
            ("dotted-guide", ("note", "dot", "skip"), True),
            ("triple-pause", ("dot", "skip", "dot"), True),
            ("framed-choice", (("not wide", ("dot",), ("skip",)),), False),
            ("guide-exit", ("note", "skip", "return"), False),
            ("mark-and-stop", ("mark", "return"), False),
            ("partial-note", (("day or wide", ("skip",), mark),), False),
            ("unknown-glaze", ("skip", "glaze"), None),
            ("unknown-shade", (("not day", stop, ("shade",)),), None),
        ],
        ("silent", "calibration"): [
            ("morning-only", (("day", mark, None),), 2),
            ("wide-exit", (("wide", stop, None),), 2),
            ("shared-light", (("day and wide", mark, None),), 3),
            ("narrow-night", (("day or wide", stop, None),), 1),
            ("brush-or-stop", (("day", mark, stop),), 0),
            ("final-brush", (("wide", stop, None), "mark"), 0),
            ("final-exit", (("not day", mark, None), "return"), 0),
            ("complement", (("wide", mark, None), ("not wide", stop, None)), 0),
            ("fog-layer", ("fog",), None),
            ("blur-brush", (("day", ("blur",), mark),), None),
        ],
        ("silent", "heldout"): [
            ("repeat-light", (("day", mark, None), ("day", stop, None)), 2),
            ("inner-night", (("day", stop, (("wide", mark, None),)),), 1),
            ("angled-edge", (("not wide", (("day", mark, None),), None),), 3),
            ("two-corners", (("day and wide", mark, None),
                             ("(not day) and (not wide)", stop, None)), 2),
            ("closed-rim", (("day or wide", mark, None),
                           ("(not day) and (not wide)", stop, None)), 0),
            ("joined-arms", (("wide", (("day", stop, mark),), mark),), 0),
            ("last-pass", (("day", (("wide", mark, None),), stop),
                           ("not wide", mark, None)), 0),
            ("complete-light", (("day and wide", stop, None),
                                ("(not wide) or (not day)", mark, None)), 0),
            ("unclear-stroke", (("day and wide", ("mist",), stop),), None),
            ("opaque-edge", (("wide", mark, None), "glaze"), None),
        ],
    }
