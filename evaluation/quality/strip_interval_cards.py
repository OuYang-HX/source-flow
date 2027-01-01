"""Hand-counted paper strip lessons over inclusive integer intervals.

Columns: title, model, expected, highest finite count, least repeating n,
low, high, start, comparison, stop, update, admission cap, drawing action.
Skipped entries do not contribute a zero. A repeated counter is observed
only while the comparison still holds. Unknown rows reserve both answers.
"""


_CALIBRATION = (
    # The longest strip uses n strokes. The second uses ceil(n/2) for n > 0.
    ("blue-edge", "inputLimit", "present", 4800, None,
     0, 4800, "0", "<", "n", "i + 1", None, "mark"),
    ("paired-dots", "inputLimit", "present", 3251, None,
     -200, 7500, "n", ">", "0", "i - 2", 6501, "shade"),
    # Inclusive endpoint, exactly 3000 strokes at the last admitted n.
    ("gold-fringe", "inputLimit", "absent", 3000, None,
     1, 5000, "0", "<=", "n", "i + 1", 2999, "shade"),
    ("four-corners", "inputLimit", "absent", 4, None,
     0, 5000, "0", "<", "4", "i + 1", None, "mark"),

    # Zero is fixed only on the active side of the comparison.
    ("still-brush", "recurrence", "present", 0, 1,
     -300, 2000, "0", "<", "n", "0", None, "mark"),
    # The pair n, 3-n escapes only for n = 0 or n = 3.
    ("folded-border", "recurrence", "present", 1, -1500,
     -1500, 1500, "n", "!=", "0", "3 - i", None, "shade"),
    ("even-rings", "recurrence", "absent", 901, None,
     -800, 1800, "n", ">=", "0", "i - 2", None, "mark"),
    ("single-stamp", "recurrence", "absent", 1, None,
     0, 2000, "0", "==", "n", "i + 3", None, "shade"),

    ("borrowed-pigment", "inputLimit", "unknown", None, None,
     1, 6800, "0", "<", "n", "change(i)", 5000, "mark"),
    ("rising-stripe", "recurrence", "unknown", None, None,
     -500, 1800, "n", ">", "0", "i + 1", None, "shade"),
)


_HELDOUT = (
    # 7199, 7197, ..., 1 at the cap.
    ("woven-ribbon", "inputLimit", "present", 3600, None,
     -600, 8800, "n - 1", ">=", "0", "i - 2", 7200, "mark"),
    # The two finite rows differ: n = 0 gives zero and n = 3 gives one.
    # All other admitted endpoints miss both 0 and 3.
    ("mirrored-spots", "inputLimit", "present", 1, 1,
     0, 6500, "0", "!=", "n", "3 - i", 4600, "shade"),
    ("triple-weave", "inputLimit", "absent", 3000, None,
     1, 12000, "1", "<", "n + 1", "i + 3", 9000, "mark"),
    # Long but invariant, including when the cap excludes the upper tail.
    ("fixed-length", "inputLimit", "absent", 3200, None,
     -2200, 4500, "3200", ">", "0", "i - 1", 1800, "shade"),

    # Both members of (0, n) are strictly below n + 1. No finite row.
    ("alternating-dye", "recurrence", "present", None, 1,
     1, 2400, "0", "<", "n + 1", "n - i", None, "shade"),
    ("center-pin", "recurrence", "present", 0, 0,
     -2900, 3200, "n", "==", "0", "0", 1700, "mark"),
    # The guard fails on the first reflection for every positive n.
    ("reflected-ink", "recurrence", "absent", 1, None,
     -1700, 1700, "n", ">", "0", "n - i", None, "shade"),
    ("adjacent-lines", "recurrence", "absent", 1, None,
     -900, 4000, "n + 1", "!=", "n", "i - 1", 2400, "mark"),

    ("falling-tassel", "inputLimit", "unknown", None, None,
     -2400, 5000, "0", "<", "n", "i - 2", 3700, "shade"),
    ("borrowed-pattern", "recurrence", "unknown", None, None,
     -1800, 1800, "n + 1", "!=", "0", "change(i)", None, "mark"),
)


def cards():
    return {"calibration": _CALIBRATION, "heldout": _HELDOUT}
