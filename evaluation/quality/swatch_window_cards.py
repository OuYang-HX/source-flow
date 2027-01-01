"""Hand-labelled brush windows: name, guard, arguments, reached, violations."""


def cards():
    return {
        "calibration": [
            ("short-row", None, ("x", "y", "4"), 25, 10),
            ("left-margin", None, ("x - 1", "y", "8"), 25, 5),
            ("reverse-length", None, ("x", "3 - y", "8"), 25, 5),
            # Only the 3 by 3 square x >= 2, y >= 2 passes both lower bounds.
            ("two-margins", None, ("x - 2", "y - 2", "5"), 25, 16),
            ("wide-row", None, ("x", "y", "8"), 25, 0),
            ("remaining", None, ("x", "4 - x", "4"), 25, 0),
            ("full-band", None, ("0", "x + y", "x + y"), 25, 0),
            ("sliding-row", None, ("y", "x", "y + 4"), 25, 0),
            ("mist-origin", None, ("ink(x)", "y", "6"), None, None),
            ("mist-span", None, ("x", "y", "wash(y)"), None, None),
        ],
        "heldout": [
            ("extra-tip", "x <= y", ("x", "y - x + 1", "y"), 15, 15),
            # Only (3, 1) and (4, 0) exceed six within the triangle.
            ("stretched-start", "x + y < 5", ("2 * x", "y", "6"), 15, 2),
            ("trim-tip", "x > y", ("x - y", "y - 1", "x"), 10, 4),
            ("opposite-gaps", "x < 3", ("y - x", "x - y", "4"), 15, 12),
            ("mirrored-count", "x >= y", ("x - y", "2 * y", "x + y"), 15, 0),
            ("double-band", "x + y <= 3", ("2 * x", "2 * y", "6"), 10, 0),
            ("reserve-edge", "y > 1", ("y - 2", "x", "x + y"), 15, 0),
            ("inner-stripe", "x < y", ("x + 1", "y - x - 1", "y"), 10, 0),
            ("mist-gate", "ink(x) < y", ("y", "x", "5"), None, None),
            ("mist-count", "x > 0", ("x - 1", "wash(y)", "7"), None, None),
        ],
    }
