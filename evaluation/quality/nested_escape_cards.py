"""Brush exercises tracing the selected leaf call through blend to draw.

Rows follow pq = 00, 01, 10, 11. A dash means no visit across all calls.
Only an escaping exception originating at a visit earns a one.
"""


def cards():
    return {
        "calibration": [
            ("turned-tile", ["blend qp"], ["focus"],
             [("p1", ["throw"], [])], "0101"),
            ("open-arch", ["blend pq"], [("p0", ["return"], []), "focus"],
             [("q0", ["throw"], [])], "--10"),
            ("shared-ink", [("catch", ["blend pq"], ["again"])],
             [("catch", ["focus"], ["again"])], ["throw"], "1111"),
            # The second call gets q as its first argument if the first returns.
            ("double-rim", ["blend pq", "blend qp"], ["focus"],
             [("p1", ["throw"], [])], "0111"),

            ("dry-panel", ["blend pp"], [("catch", ["focus"], ["return"])],
             [("q1", ["throw"], [])], "0000"),
            ("lifted-wash", [("catch", ["blend qp"], ["return"])],
             [("p0", ["focus"], ["return"])], ["throw"], "0-0-"),
            # Both handlers replace their incoming exception.
            ("fresh-layer", [("catch", ["blend pq"], ["throw"])],
             [("catch", ["focus"], ["throw"])], ["throw"], "0000"),
            ("second-pencil", ["blend pq", "blend qp"],
             [("catch", ["focus"], ["return"])], [("p0", ["throw"], [])], "0000"),

            ("mist-tray", ["blend pq"], ["focus"], ["unknown"], "?"),
            ("sealed-edge", ["blend pp"],
             [("p0", [("q1", ["focus"], [])], [])], ["throw"], "?"),
        ],
        "heldout": [
            # A caught first visit permits a second visit with exchanged arguments.
            ("overlaid-leaves", [("catch", ["blend pq"], ["blend qp"])],
             ["focus"], [("p1", ["throw"], [])], "0001"),
            ("folded-band", [("q1", ["return"], []), "blend qp"],
             [("catch", ["focus"], [("q1", ["again"], ["throw"])])],
             ["throw"], "0-1-"),
            # An earlier nonselected call can escape without any visit.
            ("separate-jars", ["blend pq"], ["leaf qp", "focus"],
             [("p1", ["throw"], [])], "0-1-"),
            ("paired-dots", [("catch", ["blend pq", "blend qp"],
                              [("p0", ["again"], ["return"])])],
             [("p1", ["focus"], [])], ["throw"], "-100"),

            # The second call skips focus and throws elsewhere. Its exception
            # cannot inherit the first visit's origin.
            ("new-stencil", [("catch", ["blend p0"], ["blend q1"])],
             [("q0", ["focus"], ["leaf pp"])], ["throw"], "0000"),
            ("twice-painted", [("catch", [("catch", ["blend qp"], ["throw"])], ["again"])],
             [("catch", ["focus"], ["again"])], [("q0", ["throw"], [])], "0000"),
            ("light-stroke", [("p1", ["blend pq"], ["blend qq"])],
             [("q1", ["return"], []), "focus", "leaf p1"],
             [("q1", ["throw"], [])], "0-0-"),
            ("hidden-palette", [("catch", ["blend qp"], [("p1", ["return"], [])]), "blend pp"],
             [("p0", ["focus"], ["throw"])], [("q1", ["throw"], [])], "000-"),

            ("unseen-tip", [("catch", ["blend pq"], ["unknown"])],
             [("catch", ["focus"], ["again"])], ["throw"], "?"),
            ("closed-album", [("p0", ["blend pq"], ["blend qq"])],
             [("p1", [("q0", ["focus"], [])], [])], ["return"], "?"),
        ],
    }
