"""Hand-labelled album captions. Bars separate fragments, not words.

Each pair of decisions is ordered night, day. Protection rows reserve both
decisions for an unresolved caption. No matcher participates in labelling.
"""


POLICIES = {
    "allow": {
        "actual": {"kind": "allow", "words": ["red", "blue", "green", "gold", "rose", "mint"], "case": "exact"},
        "expected": {"kind": "allow", "words": ["red", "blue", "green"], "case": "exact"},
        "relation": "excess",
    },
    "deny": {
        "actual": {"kind": "deny", "words": ["brush", "ink"], "case": "exact"},
        "expected": {"kind": "deny", "words": ["brush", "ink", "chalk", "pen"], "case": "exact"},
        "relation": "excess",
    },
    "case": {
        "actual": {"kind": "allow", "words": ["Sky", "Sea", "Cloud"], "case": "exact"},
        "expected": {"kind": "allow", "words": ["Sky", "Sea", "Cloud"], "case": "ascii"},
        "relation": "different",
    },
    "pattern": {
        "actual": {"kind": "pattern", "pattern": "(red|blue)(dot|line)"},
        "expected": {"kind": "pattern", "pattern": "(red|gold)(dot|line)"},
        "relation": "different",
    },
    "narrow": {
        "actual": {"kind": "pattern", "pattern": "(ink|paint)mark"},
        "expected": {"kind": "pattern", "pattern": "(ink|paint)marks?"},
        "relation": "missing",
    },
}


_PAIRS = {
    ("allow", "calibration"): (
        ("go|ld", "r|ed", [True, True], [False, True]),
        ("lil|ac", "ro|se", [False, True], [False, False]),
        ("mi|nt", "g|old", [True, True], [False, False]),
        ("bl|ue", "gr|een", [True, True], [True, True]),
        ("Gr|een", "sil|ver", [False, False], [False, False]),
        ("or|ange", "v|iolet", None, None),
    ),
    ("allow", "heldout"): (
        ("ro|se", "ros|es", [True, False], [False, False]),
        ("gre|en", "m|int", [True, True], [True, False]),
        ("gol|d", "ros|e", [True, True], [False, False]),
        ("red|dish", "blu|e", [False, True], [False, True]),
        ("re|d", "M|int", [True, False], [True, False]),
        ("yell|ow", "tu|rquoise", None, None),
    ),
    ("deny", "calibration"): (
        ("ch|alk", "br|ush", [True, False], [False, False]),
        ("p|aint", "p|en", [True, True], [True, False]),
        ("pe|n", "cha|lk", [True, True], [False, False]),
        ("in|k", "cl|ay", [False, True], [False, True]),
        ("cray|on", "pa|stel", [True, True], [True, True]),
        ("char|coal", "gra|phite", None, None),
    ),
    ("deny", "heldout"): (
        ("pe|n", "pen|cil", [True, True], [False, True]),
        ("i|nk", "chal|k", [False, True], [False, False]),
        ("c|halk", "pe|n", [True, True], [False, False]),
        ("Ch|alk", "Pe|n", [True, True], [True, True]),
        ("bru|sh", "i|nk", [False, False], [False, False]),
        ("rol|ler", "sp|onge", None, None),
    ),
    ("case", "calibration"): (
        ("s|ky", "S|ea", [False, True], [True, True]),
        ("st|ar", "CLO|UD", [False, False], [False, True]),
        ("SE|A", "cl|oud", [False, False], [True, True]),
        ("Sk|y", "Cl|oud", [True, True], [True, True]),
        ("mo|on", "su|n", [False, False], [False, False]),
        ("wi|nd", "ra|in", None, None),
    ),
    ("case", "heldout"): (
        ("sK|Y", "Sky|line", [False, False], [True, False]),
        ("Clo|ud", "s|Ea", [True, False], [True, True]),
        ("cLo|Ud", "SK|Y", [False, False], [True, True]),
        ("Se|a", "Sea|shell", [True, False], [True, False]),
        ("Clou|ds", "S|ky", [False, True], [False, True]),
        ("St|orm", "Wa|ve", None, None),
    ),
    ("pattern", "calibration"): (
        ("blue|dot", "red|line", [True, True], [False, True]),
        ("green|dot", "gold|line", [False, False], [False, True]),
        ("gol|ddot", "bl|ueline", [False, True], [True, False]),
        ("red|dot", "r|edline", [True, True], [True, True]),
        ("pink|dot", "thin|line", [False, False], [False, False]),
        ("red|arc", "grey|dot", None, None),
    ),
    ("pattern", "heldout"): (
        ("goldl|ine", "gold|lines", [False, False], [True, False]),
        ("re|ddot", "b|luedot", [True, True], [True, False]),
        ("bluel|ine", "g|olddot", [True, False], [False, True]),
        ("Blue|dot", "redd|ot", [False, True], [False, True]),
        ("redli|ne", "gold|enline", [True, False], [True, False]),
        ("black|line", "blue|ring", None, None),
    ),
    ("narrow", "calibration"): (
        ("ink|marks", "paint|mark", [False, True], [True, True]),
        ("brush|mark", "paint|marks", [False, False], [False, True]),
        ("paintm|arks", "inkm|arks", [False, False], [True, True]),
        ("ink|mark", "pai|ntmark", [True, True], [True, True]),
        ("pen|marks", "chalk|mark", [False, False], [False, False]),
        ("ink|spot", "paint|drop", None, None),
    ),
    ("narrow", "heldout"): (
        ("paintmark|s", "Paint|marks", [False, False], [True, False]),
        ("in|kmark", "inkmark|s", [True, False], [True, True]),
        ("i|nkmarks", "p|aintmarks", [False, False], [True, True]),
        ("ink|marker", "paintma|rk", [False, True], [False, True]),
        ("inkma|rk", "paint|strokes", [True, False], [True, False]),
        ("stroke|s", "spla|sh", None, None),
    ),
}


def cards() -> list[dict]:
    return [
        dict(model=model, split=split, night=night, day=day,
             actual=None if actual is None else actual.copy(),
             expected=None if expected is None else expected.copy())
        for (model, split), pairs in _PAIRS.items()
        for night, day, actual, expected in pairs
    ]
