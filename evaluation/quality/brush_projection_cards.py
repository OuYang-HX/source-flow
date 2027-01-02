"""Independent hand counts for two optional brushes passed through local helpers.

Each row gives a title, shade(u,v), optional frame(u,v), caller expression,
optional early-return test, and (reached, missing). A tuple in a helper
means test, result if true, result otherwise.
"""


def cards():
    return {
        "calibration": [
            ("first-brush", "u", None, "shade(b, c)", None, (4, 2)),
            ("second-chance", ("none u", "v", "u"), None, "shade(b, c)", None, (4, 1)),
            ("second-brush", "v", None, "shade(b, c)", "none c", (2, 0)),
            ("known-fallback", ("some u", "u", "v"), None, "shade(c, b)", "none b", (2, 0)),
            ("mist-return", "mist(u)", None, "shade(b, c)", None, None),
        ],
        "heldout": [
            ("turned-frame", "u", "shade(v, u)", "frame(b, c)", "none b", (2, 1)),
            ("missing-tip", ("none v", "v", "u"), ("some u", "shade(u, v)", "u"),
             "frame(c, b)", None, (4, 3)),
            ("layered-frame", ("none u", "v", "u"), ("some v", "v", "shade(v, u)"),
             "frame(b, c)", "none b", (2, 0)),
            ("saved-brush", ("some v", "u", "v"), "shade(v, u)",
             "frame(b, c)", "none a", (1, 0)),
            ("cloud-frame", "v", ("none u", "cloud(v)", "shade(v, u)"),
             "frame(c, b)", None, None),
        ],
    }
