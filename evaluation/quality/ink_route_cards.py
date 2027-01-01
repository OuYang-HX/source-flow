"""Hand-traced drawing exercises. Each drawing starts with red a and blank b.

Rows are FF, FT, TF, TT for x and y. A blank selected ink is 1, any color
is 0, and a skipped drawing is -. A reachable opaque call reserves the
whole drawing as unknown. Aliases and choices share the original objects.
"""


_CALIBRATION = (
    ("red-copy", (
        ("alias", "p", "a"),
        ("stamp", "p", "false"),
    ), "p", "0000"),
    ("gold-copy", (
        ("alias", "p", "b"),
        ("paint", "p", "true"),
    ), "b", "0000"),
    ("fill-pale", (
        ("choose", "p", "a", "b", "x"),
        ("stamp", "p", "!x"),
    ), "p", "0000"),
    ("red-only", (
        ("choose", "p", "b", "a", "y"),
        ("skip", "y"),
    ), "p", "0-0-"),
    ("second-coat", (
        ("paint", "a", "x"),
        ("stamp", "a", "!x"),
    ), "a", "0000"),

    ("partial-dots", (
        ("alias", "p", "b"),
        ("stamp", "p", "x"),
    ), "b", "1100"),
    ("empty-well", (
        ("choose", "p", "a", "b", "y"),
        ("paint", "a", "!y"),
    ), "p", "1111"),
    ("crossed-brush", (
        ("choose", "p", "a", "b", "x"),
        ("paint", "p", "y"),
    ), "a", "0010"),
    ("short-strip", (
        ("skip", "x"),
        ("paint", "a", "!y"),
        ("alias", "p", "a"),
    ), "p", "01--"),
    ("spotted-leaf", (
        ("choose", "p", "b", "a", "x"),
        ("alias", "q", "p"),
        ("stamp", "q", "!y"),
    ), "p", "0001"),

    ("borrowed-wash", (
        ("alias", "p", "a"),
        ("opaque", "p"),
    ), "a", "?"),
    ("borrowed-stencil", (
        ("choose", "p", "a", "b", "!y"),
        ("skip", "!x"),
        ("opaque", "p"),
    ), "p", "?"),
)


_HELDOUT = (
    # Opposite choices select distinct wells even when their colors match.
    ("parallel-trays", (
        ("choose", "p", "a", "b", "x"),
        ("choose", "q", "b", "a", "x"),
        ("paint", "p", "false"),
        ("stamp", "q", "true"),
    ), "q", "0000"),
    ("bright-half", (
        ("alias", "p", "b"),
        ("choose", "q", "p", "a", "y"),
        ("stamp", "q", "y"),
        ("skip", "!y"),
    ), "p", "-0-0"),
    ("layered-petals", (
        ("choose", "p", "a", "b", "x"),
        ("choose", "q", "p", "a", "y"),
        ("paint", "q", "x"),
        ("stamp", "q", "!x"),
    ), "q", "0000"),
    ("untouched-trim", (
        ("alias", "p", "a"),
        ("choose", "q", "b", "p", "y"),
        ("paint", "q", "y"),
    ), "p", "1010"),
    ("even-bands", (
        ("choose", "p", "b", "a", "x"),
        ("stamp", "p", "x"),
        ("skip", "y"),
    ), "p", "0-0-"),

    # In the first two rows b receives paint, in the last two only stamp.
    ("diagonal-stars", (
        ("choose", "p", "a", "b", "x"),
        ("choose", "q", "b", "a", "x"),
        ("paint", "p", "y"),
        ("stamp", "q", "!y"),
    ), "b", "1001"),
    ("faded-corner", (
        ("alias", "p", "a"),
        ("paint", "p", "!x"),
        ("choose", "q", "b", "p", "y"),
        ("stamp", "q", "x"),
    ), "p", "0001"),
    ("nested-arches", (
        ("choose", "p", "b", "a", "!x"),
        ("choose", "q", "p", "b", "!y"),
        ("paint", "q", "!x"),
    ), "p", "0010"),
    ("late-bloom", (
        ("skip", "!x"),
        ("alias", "p", "b"),
        ("choose", "q", "p", "a", "y"),
        ("stamp", "q", "true"),
    ), "p", "--10"),
    ("repainted-edge", (
        ("choose", "p", "a", "b", "y"),
        ("paint", "p", "x"),
        ("skip", "!y"),
        ("alias", "q", "p"),
        ("paint", "q", "!x"),
    ), "a", "-0-1"),

    ("mixed-pigment", (
        ("alias", "p", "b"),
        ("choose", "q", "a", "p", "x"),
        ("stamp", "q", "!x"),
        ("opaque", "q"),
    ), "q", "?"),
    ("hidden-pattern", (
        ("choose", "p", "a", "b", "y"),
        ("alias", "q", "p"),
        ("skip", "x"),
        ("skip", "y"),
        ("opaque", "q"),
    ), "b", "?"),
)


def cards():
    return {"calibration": _CALIBRATION, "heldout": _HELDOUT}
