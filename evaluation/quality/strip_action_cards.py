"""Hand-counted paper strip rounds for n = 0 through 5.

Counts use -2 for skipped strips and -1 for a repeating position or pair.
An unbound change leaves the entire card unlabelled for round counts.
"""


def cards():
    return {
        "calibration": (
            ("short-ruler", "bodyUpdate", "present", (4, 3, 2, 1, 0, 0),
             "n", "<", "4", "i + 1", None, "shade"),
            ("double-notch", "bodyUpdate", "present", (3, 3, 2, 2, 1, 1),
             "6", ">", "n", "i - 2", None, "mark"),
            # The stationary strip repeats without a written update.
            ("still-band", "bodyUpdate", "absent", (-1, -1, -1, -1, -1, 0),
             "n", "<=", "4", None, None, "mark"),
            ("distant-edge", "bodyUpdate", "absent", (0, 0, 0, 0, -2, -2),
             "n", ">", "7", "i - 1", 3, "shade"),
            ("pale-ruler", "bodyUpdate", "unknown", None,
             "8", ">=", "n", "change(i)", None, "shade"),
            ("pale-notch", "bodyUpdate", "unknown", None,
             "n", "!=", "9", "change(i)", 4, "mark"),

            ("even-dots", "operation", "present", (0, 0, 0, 1, 1, 2),
             "4", "<=", "n + 1", "i + 2", None, "mark"),
            ("single-dab", "operation", "present", (1, 1, 1, 1, 1, -2),
             "7", ">", "n", "n", 4, "mark"),
            ("long-wash", "operation", "absent", (8, 7, 6, 5, 4, 3),
             "8", ">", "n", "i - 1", None, "shade"),
            ("unreached-dot", "operation", "absent", (0, 0, 0, 0, 0, 0),
             "n", "==", "9", "0", None, "mark"),
            ("misty-dot", "operation", "unknown", None,
             "n + 1", "<", "6", "change(i)", None, "mark"),
            ("misty-tick", "operation", "unknown", None,
             "4", ">", "n", "change(i)", 2, "mark"),
        ),
        "heldout": (
            # The two positions 4 and -1 both stay below 8.
            ("mirror-fold", "bodyUpdate", "present", (-1, -1, -1, -1, -2, -2),
             "4", "<", "8", "3 - i", 3, "mark"),
            ("odd-rungs", "bodyUpdate", "present", (4, 4, 3, 3, 2, 2),
             "7", ">=", "n", "i - 2", None, "shade"),
            ("fixed-tab", "bodyUpdate", "absent", (-1, -1, -1, -1, -2, -2),
             "6", ">=", "n", None, 3, "shade"),
            ("outer-tab", "bodyUpdate", "absent", (0, 0, 0, 0, 0, 0),
             "9", "<", "n + 1", "1", None, "mark"),
            ("faint-tab", "bodyUpdate", "unknown", None,
             "n + 1", "==", "4", "change(i)", 4, "shade"),
            ("faint-rung", "bodyUpdate", "unknown", None,
             "7", "!=", "n + 1", "change(i)", None, "mark"),

            # Reflection alternates 6 and n - 6. Neither equals n.
            ("reflected-dabs", "operation", "present", (-1, -1, -1, -1, -1, -1),
             "6", "!=", "n", "n - i", None, "mark"),
            # Only the fifth strip starts at equality and stays there.
            ("anchored-dab", "operation", "present", (0, 0, 0, 0, -1, 0),
             "4", "==", "n", "i", None, "mark"),
            ("spaced-wash", "operation", "absent", (3, 3, 2, 2, 1, 1),
             "n + 1", "<", "7", "i + 2", None, "shade"),
            ("outside-stamp", "operation", "absent", (0, 0, 0, 0, 0, -2),
             "8", "<=", "n", "i + 1", 4, "mark"),
            ("blurred-stamp", "operation", "unknown", None,
             "9", ">", "n + 1", "change(i)", 3, "mark"),
            ("blurred-dab", "operation", "unknown", None,
             "n", ">=", "4", "change(i)", None, "mark"),
        ),
    }
