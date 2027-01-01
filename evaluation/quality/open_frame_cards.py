def cards():
    return {
        ("field", "calibration"): (
            ("field-leading-ink", "mixed", ("x", "`a`")),
            ("field-open-tail", "mixed", ("`", "x", "|`", "y")),
            ("field-covered-strip", "never", ("`", "x", "`")),
            ("field-covered-pair", "never", ("a`|", "y", "x", "`a")),
            ("field-hazy-rim", "unknown", ("`a", "?", "`", "x")),
            ("field-hazy-center", "unknown", ("a`", "!", "y", "`")),
        ),
        ("field", "heldout"): (
            ("field-echo", "mixed", ("`|", "x", "`a", "x")),
            ("field-middle-gap", "mixed", ("`", "y", "`", "x", "`|`")),
            ("field-twin-panels", "never", ("`", "x", "`a`", "y", "|`")),
            ("field-folded-band", "never", ("a`", "y", "|", "y", "``|`")),
            ("field-blurred-gap", "unknown", ("`|`", "?", "`", "x", "`")),
            ("field-blurred-echo", "unknown", ("y", "`", "!", "y", "|`")),
        ),
        ("breaks", "calibration"): (
            ("breaks-open-strip", "mixed", ("`a`", "x", "a")),
            ("breaks-adjacent-strokes", "mixed", ("x", "y", "`|`")),
            ("breaks-covered-tail", "never", ("a`", "y", "`")),
            ("breaks-covered-strokes", "never", ("`a", "x", "y", "a`")),
            ("breaks-faint-start", "unknown", ("?", "`a", "y", "`")),
            ("breaks-faint-end", "unknown", ("`", "x", "`a", "!")),
        ),
        ("breaks", "heldout"): (
            ("breaks-repeated-stroke", "mixed", ("``", "x", "x", "`a`")),
            ("breaks-center-pair", "mixed", ("`", "y", "`", "y", "x", "`a`")),
            ("breaks-covered-echo", "never", ("`", "x", "``", "x", "`a")),
            ("breaks-split-panels", "never", ("|`", "y", "`|`", "x", "y", "`")),
            ("breaks-hazy-pair", "unknown", ("`", "x", "`", "?", "y")),
            ("breaks-hazy-fold", "unknown", ("`a`", "!", "`", "y", "a`")),
        ),
    }
