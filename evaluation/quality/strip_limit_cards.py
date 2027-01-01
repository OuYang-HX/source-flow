"""Hand-counted paper strips for n = 0 through 5.

Each row gives title, model, verdict, counts, start, comparison, stop,
update, cap and decoration. A skipped strip has count -2, a repeating
strip has count -1. Unknown exercises omit the entire count vector.
"""


def cards():
    return {
        "calibration": (
            ("growing-border", "inputLimit", "present", (0, 1, 2, 3, 4, 5),
             "0", "<", "n", "i + 1", None, "mark"),
            ("reverse-fringe", "inputLimit", "present", (2, 3, 4, 5, 6, 7),
             "n + 1", ">=", "0", "i - 1", None, "shade"),
            ("short-ribbon", "inputLimit", "absent", (0, 1, 2, 3, -2, -2),
             "0", "<", "n", "i + 1", 3, "shade"),
            # All strips receive the same five marks.
            ("uniform-dots", "inputLimit", "absent", (5, 5, 5, 5, 5, 5),
             "1", "<=", "5", "i + 1", None, "mark"),
            ("hidden-fold", "inputLimit", "unknown", None,
             "0", "<=", "n", "change(i)", None, "shade"),
            ("outward-lines", "inputLimit", "unknown", None,
             "n", ">", "0", "i + 1", None, "mark"),

            # With no update, only the strip starting on the second tick repeats.
            ("still-knot", "recurrence", "present", (0, 0, -1, 0, 0, 0),
             "n", "==", "2", None, None, "mark"),
            # Only 0 and 3 are visited by the reflected pen.
            ("mirror-tip", "recurrence", "present", (0, -1, -1, 1, -1, -1),
             "0", "!=", "n", "3 - i", None, "shade"),
            ("single-pleat", "recurrence", "absent", (0, 1, 1, 1, 1, 1),
             "n", "!=", "0", "0", None, "mark"),
            ("paired-holes", "recurrence", "absent", (0, 1, 1, 2, 2, 3),
             "n", ">", "0", "i - 2", None, "shade"),
            ("unseen-loop", "recurrence", "unknown", None,
             "n", "!=", "1", "change(i)", 4, "mark"),
            ("descending-edge", "recurrence", "unknown", None,
             "0", "<", "n + 1", "i - 1", None, "shade"),
        ),
        "heldout": (
            # The inclusive upper tick admits a fourth mark only at n=5.
            ("even-pinholes", "inputLimit", "present", (1, 2, 2, 3, 3, 4),
             "0", "<=", "n + 1", "i + 2", None, "mark"),
            ("capped-trim", "inputLimit", "present", (0, 1, 2, 3, 4, -2),
             "n", ">=", "1", "i - 1", 4, "shade"),
            ("spaced-strokes", "inputLimit", "absent", (3, 2, 2, 1, 1, 0),
             "n", "<", "5", "i + 2", None, "shade"),
            # Skipped strips do not introduce variation among the admitted ones.
            ("equal-frills", "inputLimit", "absent", (4, 4, 4, -2, -2, -2),
             "8", ">", "0", "i - 2", 2, "mark"),
            ("blurred-rim", "inputLimit", "unknown", None,
             "n + 1", ">", "1", "change(i)", 3, "mark"),
            ("receding-dashes", "inputLimit", "unknown", None,
             "n", "<=", "4", "i - 2", None, "shade"),

            # From 1 the next tick is n-1. Two positive ticks repeat, including
            # the fixed point at n=2.
            ("folded-tail", "recurrence", "present", (1, 1, -1, -1, -1, -2),
             "1", ">", "0", "n - i", 4, "shade"),
            ("locked-band", "recurrence", "present", (-1, -1, -1, 0, 0, 0),
             "n + 1", "<=", "3", "i", None, "mark"),
            # Only a start below 2 enters. Both possible reflections reach 2 or 3.
            ("reflected-corner", "recurrence", "absent", (1, 1, 0, 0, 0, 0),
             "n", "<", "2", "3 - i", None, "shade"),
            ("matched-notch", "recurrence", "absent", (1, 1, 0, 1, -2, -2),
             "2", "!=", "n", "n", 3, "mark"),
            ("missing-crease", "recurrence", "unknown", None,
             "n + 1", "==", "4", "change(i)", None, "shade"),
            ("drifting-ticks", "recurrence", "unknown", None,
             "n + 1", ">=", "3", "i + 2", 4, "mark"),
        ),
    }
