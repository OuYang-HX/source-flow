"""Hand counts of ink reads and timing disagreements across eight rows."""


def cards():
    return {
        "calibration": [
            ("reverse-gate", "enabled or ink", 4, 8),
            ("width-gate", "wide and ink", 4, 4),
            ("first-stroke", "ink or enabled", 8, 4),
            ("extra-width", "(enabled and wide) and ink", 2, 2),
            ("plain-gate", "enabled and ink", 4, 0),
            ("negative-guard", "(not enabled) or ink", 4, 0),
            ("invert-mark", "enabled and (not ink)", 4, 0),
            ("late-width", "(enabled and ink) or wide", 4, 0),
            ("mist-gate", "mist(enabled) and ink", None, None),
            ("wash-gate", "wash(wide) or ink", None, None),
        ],
        "heldout": [
            ("open-band", "(enabled or wide) and ink", 6, 2),
            ("skip-pair", "(enabled and wide) or (not ink)", 6, 6),
            ("early-width", "wide or (enabled and ink)", 2, 2),
            ("split-colors", "((wide and (not enabled)) or (enabled and (not wide))) and ink", 4, 4),
            ("union-bands", "((enabled and wide) or (enabled and (not wide))) and ink", 4, 0),
            ("fold-border", "(not (enabled or (enabled and wide))) or ink", 4, 0),
            ("inner-mark", "enabled and (ink or (not wide))", 4, 0),
            ("reverse-frame", "not ((not enabled) or ((not ink) and wide))", 4, 0),
            ("cloud-border", "cloud(enabled) and (ink or wide)", None, None),
            ("hidden-layer", "(not glaze(wide)) or (ink and enabled)", None, None),
        ],
    }
