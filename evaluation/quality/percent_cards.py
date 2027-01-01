"""Hand-labelled color captions. Join the fragments before comparing words.

Decisions are in night, day order. A plus is a literal color separator.
The final pair in each group reserves unknown captions.
"""

MODELS = {"double": 174, "encoded": 177}


def _colors():
    return dict(kind="allow", case="exact",
                words=["red", "blue", "gold", "mint", "rose", "cyan", "navy",
                       "pink", "lime", "teal", "red+blue", "蓝", "红", "金"])


def _decoded(count):
    return dict(kind="rewrite", steps=[dict(op="percent-decode", mode="component")
                                       for _ in range(count)], test=_colors())


POLICIES = {
    "double": dict(actual=_decoded(2), expected=_decoded(1), relation="different"),
    "encoded": dict(actual=_colors(), expected=_decoded(1), relation="different"),
}


_TT = (True, True)
_TF = (True, False)
_FT = (False, True)
_FF = (False, False)


_PAIRS = {
    ("double", "calibration"): (
        ("%25|72ed", "bl|ue", _TT, _FT),
        ("lil|ac", "g%25|6Fld", _FT, _FF),
        ("mi|n%2574", "r%256F|se", _TT, _FF),
        ("%62|lue", "g|old", _TT, _TT),
        ("si|lver", "%25|52ed", _FF, _FF),
        ("cor|al", "pl|um", None, None),
    ),
    ("double", "heldout"): (
        # One pass leaves the three escaped UTF-8 bytes of 蓝.
        ("%25E8%2593|%259D", "红|金", _TF, _FF),
        ("red+|blue", "red%25|2Bblue", _TT, _TF),
        ("%256E|%2561vy", "%70%25|69nk", _TT, _FF),
        ("%E7%BA|%A2", "r%65d+|bl%75e", _TT, _TT),
        ("%2563y|an+", "mi|nt%252B", _FF, _FF),
        ("浅|蓝", "深|红", None, None),
    ),
    ("encoded", "calibration"): (
        ("%72|ed", "mi|nt", _FT, _TT),
        ("o|chre", "bl%75|e", _FF, _FT),
        ("c|%79an", "n%61|vy", _FF, _TT),
        ("go|ld", "r|ose", _TT, _TT),
        ("R|ed", "blue|+", _FF, _FF),
        ("iv|ory", "vio|let", None, None),
    ),
    ("encoded", "heldout"): (
        ("%E8|%93%9D", "金|红", _FF, _TF),
        ("red|+blue", "red%2b|blue", _TF, _TT),
        ("%E9%87|%91", "%6c%69|me", _FF, _TT),
        # A single pass leaves an escaped letter, not the color teal.
        ("te%25|61l", "te|al", _FT, _FT),
        ("%E7%BA%A2|蓝", "pi%6E|k+", _FF, _FF),
        ("青|绿", "蓝|紫", None, None),
    ),
}


def cases():
    return [
        dict(model=model, split=split, night=night, day=day, actual=actual, expected=expected)
        for (model, split), pairs in _PAIRS.items()
        for night, day, actual, expected in pairs
    ]
