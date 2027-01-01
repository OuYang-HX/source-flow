"""Name, tone return expression, actual predicate, reached and disagreements."""


def cards():
    return {
        "calibration": [
            ("include-zero", "x - 1", "code <= 0", 7, 1),
            ("all-nonzero", "x + 1", "code != 0", 7, 4),
            ("input-sign", "2 - x", "x < 0", 7, 4),
            ("opposite-sign", "2 * x", "code >= 0", 7, 7),
            ("direct-test", "x - 2", "code < 0", 7, 0),
            ("reverse-order", "1 - x", "0 > code", 7, 0),
            ("double-tone", "x + 2", "2 * code < 0", 7, 0),
            ("shift-bound", "3 * x", "code + 1 < 1", 7, 0),
            ("mist-shade", "mist(x)", "code < 0", None, None),
            ("cloud-edge", "x - 3", "cloud(code) > 0", None, None),
        ],
        "heldout": [
            ("lost-stripe", "2 * x - 2", "(code < 0) and (x != 0)", 7, 1),
            ("bonus-pair", "x + 2", "(code < 0) or (x >= 2)", 7, 2),
            # code + x is always one. Only inputs 2 and 3 need a mark.
            ("cancel-shade", "1 - x", "code + x < 0", 7, 2),
            ("shift-scale", "x - 2", "code * 2 + 3 < 0", 7, 1),
            ("remove-zero", "x + 1", "(code <= 0) and (code != 0)", 7, 0),
            ("restore-tip", "1 - x", "(code + 2 <= 0) or (x == 2)", 7, 0),
            ("shared-offset", "2 * x - 1", "code + x < x", 7, 0),
            ("bound-stripe", "x - 1", "(x < 1) and (code < 2)", 7, 0),
            ("hidden-wash", "wash(x) + 1", "(code == 0) or (x > 1)", None, None),
            ("hidden-tint", "x + 3", "(x < 2) and (tint(code) < 0)", None, None),
        ],
    }
