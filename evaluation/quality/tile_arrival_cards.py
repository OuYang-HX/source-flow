"""Drawing paths and hand-counted visits for integer x from -12 to 15.

Each branch gives (condition, then steps, else steps). A comparison's
left operand is x. None reserves a guard with an unknown classroom call.
"""


def cards():
    yield "calibration", "past-frame", [
        ((">", 15), ["emit"], []),
    ], 0
    yield "calibration", "thin-slot", [
        (("and", (">", 3), ("<", 4)), ["emit"], []),
    ], 0
    yield "calibration", "closed-gap", [
        (("<", 5), ["return"], []), (("<", 4), ["emit"], []),
    ], 0
    yield "calibration", "opposite-edges", [
        (("==", 2), [(("!=", 2), ["emit"], [])], []),
    ], 0

    yield "calibration", "last-dot", [
        ((">=", 15), ["emit"], []),
    ], 1
    yield "calibration", "short-stripe", [
        (("and", (">=", 1), ("<=", 4)), ["emit"], []),
    ], 4
    yield "calibration", "open-border", [
        (("<", 0), ["return"], []), "emit",
    ], 16
    yield "calibration", "inside-panel", [
        (("<", 9), [((">", 4), ["emit"], [])], []),
    ], 4

    yield "calibration", "mist-dot", [
        (("ink",), ["emit"], []),
    ], None
    yield "calibration", "hazy-band", [
        (("wash",), ["return"], []), ((">=", 1), ["emit"], []),
    ], None

    yield "heldout", "covered-strip", [
        (("<=", 2), ["return"], []), ((">=", 3), ["return"], []), "emit",
    ], 0
    yield "heldout", "turned-edge", [
        (("or", ("<", 2), (">", 6)), ["return"], []),
        (("<=", 6), ["return"], ["emit"]),
    ], 0
    yield "heldout", "folded-notch", [
        (("!=", 5), ["return"], [(("or", ("<", 5), (">", 5)), ["emit"], [])]),
    ], 0
    yield "heldout", "crossed-lines", [
        ((">", 7), ["return"], []),
        ((">", 2), [(("or", ("==", 2), ("==", 8)), ["emit"], [])], []),
    ], 0

    # Only 3 remains between the two early exits.
    yield "heldout", "center-pin", [
        (("<", 3), ["return"], []), ((">", 3), ["return"], []), "emit",
    ], 1
    # The two separated bands contain 12 negative and 6 high tones.
    yield "heldout", "split-ink", [
        (("and", (">=", 0), ("<", 10)), ["return"], ["emit"]),
    ], 18
    yield "heldout", "paired-dots", [
        (("==", 4), ["return"], []),
        (("or", ("==", 2), ("==", 6)), [((">", 1), ["emit"], [])], []),
    ], 2
    yield "heldout", "inner-stripe", [
        (("<=", 8), [(("==", 5), ["return"], [])], ["return"]),
        ((">=", 3), ["emit"], []),
    ], 5

    yield "heldout", "soft-patch", [
        ((">", 9), ["return"], [(("ink",), ["return"], ["emit"])]),
    ], None
    yield "heldout", "clouded-grid", [
        (("==", 0), ["return"], []),
        (("and", (">", 2), ("wash",)), ["emit"], []),
    ], None
