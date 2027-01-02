"""Drawing steps with hand counts (arrivals, missing brushes).

Each pick is independent. A copy preserves presence. A test tuple gives
the predicate, true steps and false steps. None reserves opaque operations.
"""


def cards():
    a, b, c = "pick a", "pick b", "pick c"
    stop = ("return",)
    return {
        "calibration": [
            ("first-tone", (a, "emit a"), (2, 1)),
            ("copied-tone", (a, "copy b a", "emit b"), (2, 1)),
            ("neighbor-test", (a, b, ("some a", ("emit b",), ())), (2, 1)),
            ("new-tone", (a, "copy b a", a, ("none b", stop, ()), "emit a"), (2, 1)),
            ("early-pause", (a, ("none a", stop, ()), "emit a"), (1, 0)),
            ("inside-frame", (a, ("some a", ("emit a",), ())), (1, 0)),
            ("copy-test", (a, "copy b a", ("some b", ("emit a",), ())), (1, 0)),
            ("other-arm", (a, "copy b a", ("none a", stop, ("emit b",))), (1, 0)),
            ("ink-cloud", (a, "mist a", "emit a"), None),
            ("blur-copy", (a, "copy b a", "wash b", "emit b"), None),
        ],
        "heldout": [
            ("spare-brush", (a, b, ("none a", ("copy a b",), ()), "emit a"), (4, 1)),
            ("swap-brush", (a, b, ("some a", ("copy a b",), ()), "emit a"), (4, 3)),
            ("third-choice", (a, b, c, ("none b", stop, ()),
                              ("some c", ("copy a b",), ()), "emit a"), (4, 1)),
            ("changed-copy", (a, b, "copy c a", ("none c", stop, ()), "copy c b",
                              ("none c", ("emit c",), ())), (1, 1)),
            ("check-spare", (a, b, ("none a", ("copy a b",), ()),
                             ("none a", stop, ()), "emit a"), (3, 0)),
            ("spare-arm", (a, b, ("some b", ("copy a b",), stop), "emit a"), (2, 0)),
            ("guarded-choice", (a, b, c, ("none a", stop, ()), ("none b", stop, ()),
                                ("some c", ("copy c a",), ("copy c b",)), "emit c"), (2, 0)),
            ("saved-tone", (a, "copy b a", a, ("some a", ("copy b a",), ()),
                            ("some b", ("emit b",), ())), (3, 0)),
            ("unknown-spare", (a, b, ("none a", ("copy a b",), ()), "blur a", "emit a"), None),
            ("unknown-layer", (a, "copy b a", a, "glaze b",
                               ("some a", ("emit b",), ())), None),
        ],
    }
