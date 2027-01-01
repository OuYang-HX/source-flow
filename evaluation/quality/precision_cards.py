"""Hand-labelled paper dimensions for both binary32 and binary64."""


def cards():
    return dict(
        calibration=[
            # The large translation is undone only after the low bits are rounded.
            ("large-offset", ("-", ("mix", "1099511627776.0", "0.1"), "1099511627776.0"), "0.000001", True),
            ("empty-scale", ("/", "0.5", "0.0"), "0.000001", None),
            ("ochre-dot", "0.1", "0", True),
            ("paired-wash", ("+", "0.1", "0.2"), "0", True),
            ("third-panel", ("/", "1.0", "3.0"), "0", True),
            ("trimmed-band", ("-", ("+", "1.0", "0.1"), "1.0"), "0", True),
            ("soft-rim", ("fade", ("copy", "0.7"), "0.5"), "0", True),

            ("eighth-tile", "0.125", "0", False),
            ("half-stripe", ("*", "0.25", "2.0"), "0", False),
            ("washed-edge", ("+", "0.1", "0.2"), "0.000001", False),
            ("matching-dots", ("-", ("copy", "0.6"), "0.6"), "0", False),
            ("even-fold", ("mix", "0.125", "0.375"), "0", False),

            ("hidden-stroke", ("bad", "0.25"), "0", None),
            ("empty-divisions", ("/", "2.0", "0.0"), "0", None),
        ],
        heldout=[
            ("far-rail", ("+", ("-", "0.2", "2199023255552.0"), "2199023255552.0"), "0.000001", True),
            ("opaque-tip", ("bad", ("copy", "0.5")), "0", None),
            ("overlaid-ink", ("mix", ("fade", "0.3", "0.5"), "0.25"), "0", True),
            ("short-border", ("-", ("-", ("+", "1.0", "0.1"), "1.0"), "0.1"), "0", True),
            ("woven-grain", ("copy", ("/", ("mix", "1.0", "4.0"), "7.0")), "0", True),
            ("faint-tint", ("*", ("-", "1.0", "0.4"), "0.25"), "0", True),
            ("recovered-arc", ("-", ("-", "8.0", "0.2"), "7.8"), "0", False),
            ("shifted-rim", ("-", ("+", "4.0", "0.1"), "4.0"), "0", True),

            ("balanced-pair", ("-", ("mix", "0.2", "0.4"), ("mix", "0.4", "0.2")), "0", False),
            ("quarter-frame", ("/", ("fade", "1.5", "2.0"), "4.0"), "0", False),
            ("fine-outline", ("-", ("+", "4.0", "0.1"), "4.0"), "0.000001", False),
            ("scaled-dot", ("copy", ("fade", "0.1", "10.0")), "0", False),

            ("blank-span", ("/", "0.75", ("-", "2.5", "2.5")), "0", None),
            ("veiled-pattern", ("mix", "0.5", ("bad", "0.8")), "0.000001", None),
        ],
    )
