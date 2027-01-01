"""Hand-labelled number-line exercises for two independent drawing coordinates."""


# Family, ordered expressions, and componentwise minima over x,y in {1,2,3,4}.
_CALIBRATION = {
    "sample": (
        ("left-rim", ("x + 2", "y", "x + 4"), (-1, 1)),
        ("high-dot", ("2 * y", "y", "y + 3"), (1, -2)),
        ("thin-stripe", ("x + y", "x + y", "x + y + 1"), (0, 0)),
        ("sliding-band", ("9 - x", "4 - x", "12"), (5, 3)),
        ("woven-band", ("x * y", "2", "11"), None),
    ),
    "past": (
        ("long-tail", ("x + y", "x + 3"), (-2,)),
        ("double-step", ("2 * x", "7"), (-2,)),
        ("adjacent-dots", ("x + 3", "x + 4"), (0,)),
        ("paired-dashes", ("5 - y", "9 - y"), (3,)),
        ("split-tail", ("x / y", "y + 2"), None),
    ),
    "before": (
        ("short-tip", ("x", "y", "x + 2"), (-1,)),
        ("triple-tip", ("2 * x", "1", "3 * x"), (-3,)),
        ("joined-strokes", ("x + 1", "y - 1", "x + y"), (0,)),
        ("balanced-strokes", ("7 - y", "y", "x"), (3,)),
        ("crossed-strokes", ("x", "x * y", "5"), None),
    ),
    "under": (
        ("low-arc", ("x + 1", "y"), (-2,)),
        ("raised-arc", ("2 * y", "y + 3"), (-2,)),
        ("touching-arcs", ("x + y", "2 * x - 3"), (0,)),
        ("parallel-arcs", ("6 - x", "3 - x"), (3,)),
        ("divided-arc", ("4", "x / y"), None),
    ),
}

_HELDOUT = {
    "sample": (
        ("offset-pins", ("2 * x + y", "x + 2 * y", "3 * x + y"), (-3, 0)),
        ("closing-frame", ("6 - y", "x + 2", "8 - x"), (-4, -2)),
        ("nested-border", ("x + 2 * y", "2 * y + 1", "x + 3 * y + 2"), (0, 2)),
        ("reflected-pin", ("(0 - x) + 8", "2", "10 - x"), (2, 1)),
        ("scaled-border", ("y + 1", "x / y", "x + 6"), None),
    ),
    "past": (
        ("turned-line", ("3 * y - x", "2 * y"), (-4,)),
        ("closing-lines", ("8 - x - y", "x + y + 2"), (-3,)),
        ("folded-line", ("2 * (x + y)", "3 * x + 2 * y"), (0,)),
        ("backward-line", ("0 - y", "x - y + 3"), (3,)),
        ("crossed-lines", ("x + 5", "x * y"), None),
    ),
    "before": (
        ("leaning-post", ("x - y", "2 * y", "2 * x + 1"), (-4,)),
        ("shifted-post", ("2 * (y + 1)", "x", "x + 7"), (-3,)),
        ("joined-posts", ("5 - x", "2 * x + y", "y + 6"), (0,)),
        ("balanced-posts", ("x + y", "8 - x", "y + 5"), (3,)),
        ("split-post", ("x / y", "3", "y + 2"), None),
    ),
    "under": (
        ("narrow-arch", ("3 * x - y", "x + 2"), (-4,)),
        ("reverse-arch", ("0 - y", "x - y"), (-4,)),
        ("double-arch", ("2 * (x + y)", "x + 2 * y + 1"), (0,)),
        ("wide-arch", ("10 - y", "x + 1"), (1,)),
        ("woven-arch", ("x * y", "x + 2"), None),
    ),
}


def cards() -> list[dict]:
    return [
        {"model": model, "family": family, "split": split, "args": args, "margins": margins}
        for split, groups in (("calibration", _CALIBRATION), ("heldout", _HELDOUT))
        for model, drawings in groups.items()
        for family, args, margins in drawings
    ]
